"""Every rule about claims lives here. The web views and the chat agent both call it."""
import logging
from datetime import date
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core import spa
from insurance.models import Policy

from .models import Claim, ClaimDocument, ClaimStep, DocumentRequirement

logger = logging.getLogger(__name__)

CLAIMABLE_POLICY_STATUSES = ('ACTIVE', 'EXPIRED', 'LAPSED')
MAX_FILES_PER_REQUIREMENT = 5

_SIGNATURES = (
    (b'\xff\xd8\xff', 'image/jpeg'),
    (b'\x89PNG\r\n\x1a\n', 'image/png'),
    (b'%PDF-', 'application/pdf'),
)


class ClaimError(Exception):
    """A problem the customer can fix. The message is safe to show."""


# ---------------------------------------------------------------- reading
def claimable_policies(user):
    return (Policy.objects.filter(user=user, status__in=CLAIMABLE_POLICY_STATUSES)
            .select_related('product').order_by('-start_date'))


def claims_for(user):
    return Claim.objects.filter(policy__user=user).select_related('policy__product')


def process_for(product_type, language='en'):
    """Steps and documents for one kind of insurance. Needs no login."""
    return {
        'product_type': product_type,
        'steps': list(ClaimStep.objects.filter(product_type=product_type)
                      .order_by('step_number').values_list('description', flat=True)),
        'documents': [
            {'code': r.code, 'name': r.label(language), 'help': r.help_text, 'mandatory': r.is_mandatory}
            for r in DocumentRequirement.objects.filter(product_type=product_type)
        ],
    }


def missing_details(claim):
    missing = []
    if not claim.incident_date:
        missing.append('incident_date')
    if not claim.claim_amount:
        missing.append('claim_amount')
    if len(claim.description.strip()) < 10:
        missing.append('description')
    return missing


def checklist(claim, language='en'):
    """What the claim still needs, in a JSON-safe shape used by the API, the page and the agent."""
    documents = {}
    for doc in claim.documents.defer('data'):
        documents.setdefault(doc.requirement_id, []).append({
            'id': doc.id,
            'name': doc.file_name,
            'status': doc.check_status,
            'note': doc.check_note,
            'url': reverse('claim_document', args=[doc.id]),
        })
    items = [
        {
            'code': r.code,
            'name': r.label(language),
            'help': r.help_text,
            'mandatory': r.is_mandatory,
            'files': documents.get(r.id, []),
        }
        for r in DocumentRequirement.objects.filter(product_type=claim.policy.product.product_type)
    ]
    missing_docs = [i['name'] for i in items if i['mandatory'] and not i['files']]
    details = missing_details(claim)
    return {
        'claim_id': claim.id,
        'policy_number': claim.policy.policy_number,
        'product': claim.policy.product.name,
        'status': claim.status,
        'status_label': claim.get_status_display(),
        'editable': claim.is_editable,
        'amount': str(claim.claim_amount or ''),
        'incident_date': claim.incident_date.isoformat() if claim.incident_date else '',
        'documents': items,
        'missing_documents': missing_docs,
        'missing_details': details,
        'ready': claim.is_editable and not missing_docs and not details,
        'admin_note': claim.admin_note,
        'ai_consent': bool(claim.ai_consent_at),
        'assessment': assessment(claim),
        'urls': {
            'assess': f'/api/claims/{claim.id}/assessment/',
            'detail': spa.claim(claim.id),
            'upload': reverse('claim_upload', args=[claim.id]),
            'submit': reverse('claim_submit', args=[claim.id]),
        },
    }


def assessment(claim):
    """The latest first opinion, without the internal notes."""
    latest = claim.assessments.first()
    if latest is None:
        return None
    return {
        'verdict': latest.verdict, 'estimate': str(latest.estimate or ''), 'checks': latest.checks, 'clauses': latest.clauses,
        'missing': latest.missing, 'summary': latest.summary, 'complete': latest.complete,
        'created_at': latest.created_at.isoformat(),
    }


# ---------------------------------------------------------------- writing
def _clean_amount(policy, value):
    try:
        amount = Decimal(str(value).replace(',', '').replace('₹', '').strip())
    except InvalidOperation:
        raise ClaimError("Please give the claim amount as a number.")
    if not amount.is_finite() or amount <= 0:
        raise ClaimError("The claim amount must be more than zero.")
    if amount > policy.sum_assured:
        raise ClaimError(f"The claim amount cannot be more than your cover of ₹{policy.sum_assured:,.0f}.")
    return amount.quantize(Decimal('0.01'))


def _clean_incident_date(policy, value):
    if not isinstance(value, date):
        try:
            value = date.fromisoformat(str(value).strip())
        except ValueError:
            raise ClaimError("Please give the date of the incident as year-month-day.")
    if value > timezone.localdate():
        raise ClaimError("The incident date cannot be in the future.")
    if not policy.start_date <= value <= policy.expiry_date:
        raise ClaimError(
            f"This policy covers {policy.start_date:%d %b %Y} to {policy.expiry_date:%d %b %Y}. "
            "The incident date is outside that period."
        )
    return value


def find_policy(user, policy_number=None, product_type=None):
    """The policy a claim is about, when the customer's own data leaves no doubt."""
    policies = list(claimable_policies(user).select_related('product'))
    if policy_number:
        exact = [p for p in policies if p.policy_number.lower() == policy_number.strip().lower()]
        if not exact:
            raise ClaimError("I could not find that policy among your policies that can be claimed on.")
        return exact[0]
    fitting = [p for p in policies if not product_type or p.product.product_type == product_type]
    if len(fitting) > 1:
        open_ids = set(claims_for(user).filter(status=Claim.Status.DRAFT).values_list('policy_id', flat=True))
        in_progress = [p for p in fitting if p.pk in open_ids]
        fitting = in_progress if len(in_progress) == 1 else fitting
    if not fitting:
        raise ClaimError("You have no policy of this kind that can be claimed on.")
    if len(fitting) > 1:
        raise ClaimError("Which policy is this about? " + ", ".join(f"{p.policy_number} ({p.product.name})" for p in fitting))
    return fitting[0]


@transaction.atomic
def save_draft(user, policy_number=None, claim_id=None, incident_date=None, amount=None, description=None):
    """Create the draft for a policy, or update the one already open."""
    if claim_id:
        claim = claims_for(user).filter(pk=claim_id).first()
        if claim is None:
            raise ClaimError("I could not find that claim in your account.")
        if not claim.is_editable:
            raise ClaimError("This claim is already submitted, so it cannot be changed.")
    else:
        policy = find_policy(user, policy_number)
        claim = (claims_for(user).filter(policy=policy, status=Claim.Status.DRAFT).first()
                 or Claim(policy=policy, status=Claim.Status.DRAFT))

    if incident_date:
        claim.incident_date = _clean_incident_date(claim.policy, incident_date)
    if amount not in (None, ''):
        claim.claim_amount = _clean_amount(claim.policy, amount)
    if description:
        claim.description = description.strip()[:4000]
    claim.save()
    return claim


def detect_content_type(head):
    for signature, content_type in _SIGNATURES:
        if head.startswith(signature):
            return content_type
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp'
    return None


def add_document(claim, requirement_code, upload):
    if not claim.is_editable:
        raise ClaimError("This claim is already submitted, so documents cannot be added.")
    requirement = DocumentRequirement.objects.filter(
        product_type=claim.policy.product.product_type, code=requirement_code).first()
    if requirement is None:
        raise ClaimError("This document is not needed for this claim.")
    if upload.size > settings.CLAIM_DOCUMENT_MAX_BYTES:
        limit = settings.CLAIM_DOCUMENT_MAX_BYTES // (1024 * 1024)
        raise ClaimError(f"The file is too large. Please upload a file under {limit} MB.")
    data = upload.read()
    content_type = detect_content_type(data[:16])  # trust the bytes, not the browser's label
    if content_type is None:
        raise ClaimError("Please upload a photo (JPG, PNG, WEBP) or a PDF.")
    if claim.documents.filter(requirement=requirement).count() >= MAX_FILES_PER_REQUIREMENT:
        raise ClaimError("You have added enough files for this document.")

    document = ClaimDocument(
        claim=claim, requirement=requirement, file_name=upload.name[-200:],
        content_type=content_type, size=len(data), data=data,
    )
    document.save()
    return document


def submit(claim):
    """Only ever called from a button the customer presses, never by the language model."""
    with transaction.atomic():
        claim = (Claim.objects.select_for_update(of=('self',))
                 .select_related('policy__product', 'policy__user').get(pk=claim.pk))
        if not claim.is_editable:
            raise ClaimError("This claim is already submitted.")
        state = checklist(claim)
        if state['missing_details']:
            raise ClaimError("Please complete: " + ", ".join(d.replace('_', ' ') for d in state['missing_details']) + ".")
        if state['missing_documents']:
            raise ClaimError("Please upload: " + ", ".join(state['missing_documents']) + ".")
        claim.status = Claim.Status.FILED
        claim.submitted_at = timezone.now()
        claim.save(update_fields=['status', 'submitted_at'])
        transaction.on_commit(lambda: _notify(claim))
    return claim


def _notify(claim):
    from .notifications import send_claim_notification
    try:
        send_claim_notification(claim.policy.user, claim)
    except Exception:  # a failed message must never undo a filed claim
        logger.exception("Claim notification failed for claim %s", claim.pk)
