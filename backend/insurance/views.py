from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.languages import normalize
from core.ratelimit import is_limited
from speech import services as speech

from . import catalog, services
from .models import FAQ, AgentRequest, Article, InsuranceProduct, Policy, PolicyDocument
from .serializers import ArticleSerializer, FAQSerializer, PolicyDocumentSerializer, PolicySerializer, ProductSerializer


def _language(request):
    return normalize(request.GET.get('lang') or request.session.get('language'))


def _products():
    return InsuranceProduct.objects.filter(is_active=True).prefetch_related('translations')


class ProductListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        products = _products().order_by('product_type', 'name')
        if request.GET.get('category'):
            products = products.filter(product_type=request.GET['category'])
        return Response(ProductSerializer(products, many=True, context={'language': _language(request)}).data)


class ProductDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        product = get_object_or_404(_products(), pk=pk)
        return Response(ProductSerializer(product, context={'language': _language(request)}).data)


@method_decorator(cache_control(public=True, max_age=86400), name='get')
class ProductAudioView(APIView):
    """The description read aloud, translated first when no curated text exists."""
    permission_classes = [AllowAny]

    def get(self, request, pk):
        if is_limited(request, 'product_audio', 20):
            return HttpResponse(status=429)
        product = get_object_or_404(_products(), pk=pk)
        language = normalize(request.GET.get('lang'))
        translation = next((t for t in product.translations.all() if t.language == language), None)
        if translation:
            text, spoken = translation.translated_description, language
        else:
            translated = speech.translate(product.description, 'en', language) if language != 'en' else None
            text, spoken = (translated, language) if translated else (product.description, 'en')
        try:
            audio = speech.synthesize(text, spoken)
        except speech.SpeechUnavailable:
            return HttpResponse(status=503, headers={'Cache-Control': 'no-store'})
        return HttpResponse(audio.data, content_type=audio.content_type)


class RealPolicyListView(APIView):
    """Real policies of insurers and government schemes, with the first line of their summary."""
    permission_classes = [AllowAny]

    def get(self, request):
        language = normalize(request.GET.get('lang'))
        rows = []
        for policy in catalog.policies():
            text = catalog.summary(policy['id'], language)
            shown = catalog.named(policy, language)
            rows.append({key: shown[key] for key in ('id', 'name', 'insurer', 'name_en', 'insurer_en', 'product_type')} | {
                'kinds': sorted({d['kind'] for d in policy['documents']}, key=lambda k: catalog.KIND_ORDER.get(k, 9)),
                'summary': text['summary'] if text else '',
            })
        return Response(rows)


class RealPolicyView(APIView):
    """One real policy: its plain summary in the language asked for, and its original documents."""
    permission_classes = [AllowAny]

    def get(self, request, policy_id):
        policy = catalog.find(policy_id)
        if policy is None:
            return Response({'error': 'Not found'}, status=404)
        language = normalize(request.GET.get('lang'))
        return Response(catalog.named(policy, language) | {'text': catalog.summary(policy_id, language)})


class RealPolicyAudioView(APIView):
    """The summary read aloud by Bhashini (or the next voice) in the language asked for."""
    permission_classes = [AllowAny]

    def get(self, request, policy_id):
        if is_limited(request, 'policy_audio', 30):
            return HttpResponse(status=429)
        policy = catalog.find(policy_id)
        text = catalog.summary(policy_id, normalize(request.GET.get('lang'))) if policy else None
        if not text:
            return HttpResponse(status=404)
        try:
            # The names said the way the voice's language writes them, so they sound right.
            audio = speech.synthesize(catalog.spoken(catalog.named(policy, text['language']), text), text['language'])
        except speech.SpeechUnavailable:
            return HttpResponse(status=503, headers={'Cache-Control': 'no-store'})
        return HttpResponse(audio.data, content_type=audio.content_type, headers={'X-Spoken-Language': text['language']})


class BuyView(APIView):
    """Creates an application for staff to approve. Connect a payment gateway here."""

    def post(self, request, pk):
        product = get_object_or_404(_products(), pk=pk)
        try:
            policy = services.apply_for(request.user, product)
        except services.PolicyError as error:
            return Response({'error': str(error)}, status=400)
        return Response(PolicySerializer(policy).data, status=201)


class MyPolicyView(APIView):
    """One of the customer's policies. PATCH changes the nominee."""

    def get(self, request, pk):
        return Response(PolicySerializer(get_object_or_404(Policy, pk=pk, user=request.user)).data)

    def patch(self, request, pk):
        policy = get_object_or_404(Policy, pk=pk, user=request.user)
        try:
            services.change_nominee(request.user, policy, request.data.get('nominee_name'),
                                    request.data.get('nominee_relation'), request.data.get('nominee_age'))
        except services.PolicyError as error:
            return Response({'error': str(error)}, status=400)
        return Response(PolicySerializer(policy).data)


class RenewView(APIView):
    def post(self, request, pk):
        policy = get_object_or_404(Policy, pk=pk, user=request.user)
        try:
            renewal = services.renew(request.user, policy)
        except services.PolicyError as error:
            return Response({'error': str(error)}, status=400)
        return Response(PolicySerializer(renewal).data, status=201)


class CallbackView(APIView):
    def post(self, request, pk):
        product = get_object_or_404(_products(), pk=pk)
        phone = ''.join(c for c in str(request.data.get('phone', '')) if c.isdigit())
        if not 10 <= len(phone) <= 12:
            return Response({'error': 'Please enter a valid phone number.', 'fields': {'phone': 'Please enter a valid phone number.'}}, status=400)
        AgentRequest.objects.create(
            user=request.user, product=product, phone_number=phone,
            preferred_language=str(request.data.get('language', 'English'))[:50],
        )
        return Response({'status': 'ok'}, status=201)


class KnowledgeView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'faqs': FAQSerializer(FAQ.objects.filter(is_active=True).order_by('id'), many=True).data,
            'articles': ArticleSerializer(
                Article.objects.filter(is_active=True).order_by('-publication_date'), many=True).data,
        })


class PolicyDocumentListView(APIView):
    """The public documents the assistant can read."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(PolicyDocumentSerializer(PolicyDocument.objects.all(), many=True).data)
