from allauth.socialaccount.models import SocialApp
from django.conf import settings
from django.http import JsonResponse
from django.middleware.csrf import get_token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Agent, Profile
from accounts.serializers import AgentSerializer
from chatbot.agent import strings
from claims.models import Claim
from claims.serializers import ClaimSummarySerializer
from core import locales
from core.languages import LANGUAGES, normalize
from insurance.models import InsuranceProduct, Policy
from insurance.serializers import PolicySerializer
from speech import services as speech


def not_found(request, path=""):
    return JsonResponse({"error": "Not found"}, status=404)


class ConfigView(APIView):
    """Everything the app needs once, at start. Also sets the CSRF cookie."""
    permission_classes = [AllowAny]

    def get(self, request):
        get_token(request)
        return Response({
            "language": normalize(request.session.get("language")),
            "languages": [
                {"code": lang.code, "name": lang.name, "native": lang.native, "speech": lang.bcp47, "rtl": lang.rtl,
                 "hears": speech.can_transcribe(lang.code), "speaks": speech.can_speak(lang.code)}
                for lang in LANGUAGES.values()
            ],
            "greetings": strings.GREETING,
            "suggestions": strings.SUGGESTIONS,
            "product_types": [{"code": c, "name": n} for c, n in InsuranceProduct.POLICY_TYPE_CHOICES],
            "server_speech": speech.can_transcribe(),
            "google_login": SocialApp.objects.filter(provider="google").exists(),
            "max_upload_bytes": settings.CLAIM_DOCUMENT_MAX_BYTES,
            "max_message_chars": settings.CHAT_MAX_MESSAGE_CHARS,
        })


class LanguageView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        code = str(request.data.get("language", ""))
        if code not in LANGUAGES:
            return Response({"error": "Unknown language"}, status=400)
        request.session["language"] = code
        return Response({"language": code})


class MessagesView(APIView):
    """Machine-translated interface text for a language the apps do not carry themselves."""
    permission_classes = [AllowAny]

    def get(self, request, code):
        if code not in LANGUAGES:
            return Response({"error": "Unknown language"}, status=404)
        response = Response(locales.interface(code))
        response["Cache-Control"] = "public, max-age=3600"
        return response


class DashboardView(APIView):
    def get(self, request):
        user = request.user
        profile, _ = Profile.objects.get_or_create(user=user)
        policies = list(Policy.objects.filter(user=user).select_related('product').order_by('expiry_date'))
        claims = Claim.objects.filter(policy__user=user).select_related('policy__product')[:20]

        agents = Agent.objects.filter(is_active=True, is_verified=True)
        if profile.city:
            nearby = agents.filter(location__icontains=profile.city)
            agents = nearby if nearby.exists() else agents
        active = [p for p in policies if p.status == 'ACTIVE']
        named = {'language': normalize(request.GET.get('lang'))}
        return Response({
            'policies': PolicySerializer(policies, many=True, context=named).data,
            'claims': ClaimSummarySerializer(claims, many=True, context=named).data,
            'agents': AgentSerializer(agents.order_by('-rating')[:3], many=True).data,
            'active_count': len(active),
            'total_coverage': sum(p.sum_assured for p in active),
        })
