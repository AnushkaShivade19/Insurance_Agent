from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from rest_framework.permissions import AllowAny

from core.rbac import can
from rest_framework.response import Response
from rest_framework.views import APIView

from core.languages import normalize
from insurance.models import InsuranceProduct
from insurance.serializers import PolicySerializer

from . import services
from .models import ClaimDocument
from .serializers import ClaimInputSerializer, ClaimSummarySerializer


def _language(request):
    return normalize(request.GET.get('lang') or request.session.get('language'))


def own_claim(request, claim_id):
    return get_object_or_404(services.claims_for(request.user), pk=claim_id)


def detail(request, claim, status=200, error=None):
    """The whole claim after every change, so the page never shows stale state."""
    language = _language(request)
    body = {
        'checklist': services.checklist(claim, language),
        'description': claim.description,
        'submitted_at': claim.submitted_at,
        'steps': services.process_for(claim.policy.product.product_type, language)['steps'],
    }
    if error:
        body['error'] = str(error)
    return Response(body, status=400 if error else status)


class ClaimListView(APIView):
    def get(self, request):
        return Response(ClaimSummarySerializer(services.claims_for(request.user), many=True).data)

    def post(self, request):
        data = ClaimInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            claim = services.save_draft(request.user, **data.validated_data)
        except services.ClaimError as error:
            return Response({'error': str(error)}, status=400)
        return detail(request, claim, status=201)


class ClaimDetailView(APIView):
    def get(self, request, claim_id):
        return detail(request, own_claim(request, claim_id))

    def patch(self, request, claim_id):
        claim = own_claim(request, claim_id)
        data = ClaimInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        changes = {k: v for k, v in data.validated_data.items() if k != 'policy_number'}
        try:
            claim = services.save_draft(request.user, claim_id=claim.pk, **changes)
        except services.ClaimError as error:
            return detail(request, claim, error=error)
        return detail(request, claim)


class UploadView(APIView):
    def post(self, request, claim_id):
        claim = own_claim(request, claim_id)
        upload = request.FILES.get('file')
        if upload is None:
            return detail(request, claim, error="Please choose a file.")
        try:
            services.add_document(claim, str(request.data.get('code', '')), upload)
        except services.ClaimError as error:
            return detail(request, claim, error=error)
        return detail(request, claim, status=201)


class SubmitView(APIView):
    def post(self, request, claim_id):
        claim = own_claim(request, claim_id)
        try:
            claim = services.submit(claim)
        except services.ClaimError as error:
            return detail(request, claim, error=error)
        return detail(request, claim)


class DocumentView(APIView):
    def get(self, request, document_id):
        document = get_object_or_404(ClaimDocument.objects.select_related('claim__policy'), pk=document_id)
        if document.claim.policy.user_id != request.user.id and not can(request.user, 'claims.view_all'):
            raise Http404
        response = HttpResponse(bytes(document.data), content_type=document.content_type)
        response['Content-Disposition'] = content_disposition_header(False, document.file_name)
        response['Cache-Control'] = 'private, no-store'
        response['Content-Security-Policy'] = "sandbox; default-src 'none'"
        return response

    def delete(self, request, document_id):
        document = get_object_or_404(
            ClaimDocument.objects.select_related('claim__policy__product').defer('data')
            .filter(claim__policy__user=request.user), pk=document_id)
        claim = document.claim
        if not claim.is_editable:
            return detail(request, claim, error="This claim is already submitted.")
        document.delete()
        return detail(request, claim)


class ClaimablePoliciesView(APIView):
    def get(self, request):
        return Response(PolicySerializer(services.claimable_policies(request.user), many=True).data)


class GuideView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, product_type):
        labels = dict(InsuranceProduct.POLICY_TYPE_CHOICES)
        if product_type not in labels:
            raise Http404
        return Response({**services.process_for(product_type, _language(request)), 'label': labels[product_type]})
