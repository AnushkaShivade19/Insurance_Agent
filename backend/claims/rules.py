"""The fixed checks on a claim, and the verdict. Plain code: no model decides anything here.

A check is pass, fail (the policy clearly does not pay), or ask (a person must look).
"""
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from django.db.models import Sum
from django.utils import timezone

from insurance.models import Policy

from .models import Claim, ClaimAssessment

PASS, FAIL, ASK = "pass", "fail", "ask"
DATE_TOLERANCE_DAYS = 3  # a certificate is often written a little after the event
_LIVE = [Claim.Status.FILED, Claim.Status.IN_REVIEW, Claim.Status.MORE_INFO, Claim.Status.APPROVED]


@dataclass
class Check:
    code: str
    status: str
    detail: str = ""

    def as_dict(self):
        return asdict(self)


def _is_renewal(policy):
    """The same plan was in force until this one began, so a waiting period does not start again."""
    return (Policy.objects.filter(user=policy.user, product=policy.product, start_date__lt=policy.start_date,
                                  expiry_date__gte=policy.start_date - timedelta(days=1), expiry_date__lte=policy.start_date + timedelta(days=1))
            .exclude(pk=policy.pk).exclude(status__in=["CANCELLED", "PENDING_APPROVAL"]).exists())


def policy_checks(claim, cause_kind=""):
    policy, terms = claim.policy, claim.policy.product.claim_terms or {}
    checks = []
    if claim.incident_date:
        inside = policy.start_date <= claim.incident_date <= policy.expiry_date
        status = FAIL if not inside or policy.status == "CANCELLED" else ASK if policy.status == "LAPSED" else PASS
        checks.append(Check("in_force", status,
                            f"Cover runs {policy.start_date:%d %b %Y} to {policy.expiry_date:%d %b %Y}."))
        waiting = terms.get("disease_waiting_days")
        if waiting and cause_kind == "disease" and not _is_renewal(policy):
            days = (claim.incident_date - policy.start_date).days
            checks.append(Check("waiting_period", PASS if days >= waiting else FAIL,
                                f"Diseases are covered after {waiting} days. This was day {days}."))
        hours = terms.get("report_within_hours")
        if hours and claim.date_filed:
            late = (timezone.localtime(claim.date_filed).date() - claim.incident_date).days > hours / 24
            checks.append(Check("reported_in_time", ASK if late else PASS, f"The loss must be reported within {hours} hours."))
    if claim.claim_amount:
        checks.append(Check("within_cover", PASS if 0 < claim.claim_amount <= policy.sum_assured else FAIL,
                            f"Cover is ₹{policy.sum_assured:,.0f}."))
        others = Claim.objects.filter(policy=policy, status__in=_LIVE).exclude(pk=claim.pk)
        claimed = others.aggregate(total=Sum("claim_amount"))["total"] or 0
        if claimed:
            left = policy.sum_assured - claimed
            checks.append(Check("cover_left", PASS if claim.claim_amount <= left else ASK,
                                f"Other claims on this policy add up to ₹{claimed:,.0f}."))
        if claim.incident_date and others.filter(incident_date=claim.incident_date).exists():
            checks.append(Check("not_duplicate", ASK, "There is another claim on this policy for the same date."))
    return checks


# ---------------------------------------------------------------- documents against the claim
def _words(name):
    return set(re.findall(r"[a-z]{2,}", (name or "").lower())) - {"mr", "mrs", "ms", "shri", "smt", "kumari", "dr"}


def document_checks(claim, documents):
    """documents: the claim's ClaimDocument rows, with `facts` when they were read."""
    checks = []
    unread = [d.requirement.name for d in documents if not d.facts]
    if unread:
        checks.append(Check("documents_read", ASK, "Not read: " + ", ".join(sorted(set(unread)))))
    bad = [d.requirement.name for d in documents if d.facts and not (d.facts.get("is_readable") and d.facts.get("is_expected"))]
    if bad:
        checks.append(Check("documents_clear", ASK, "Unclear or the wrong kind: " + ", ".join(sorted(set(bad)))))

    user = claim.policy.user
    expected = _words(f"{user.first_name} {user.last_name}")
    named = [(d.requirement.name, _words(d.facts.get("person_name"))) for d in documents if d.facts]
    named = [(name, words) for name, words in named if words]
    if expected and named:
        different = [name for name, words in named if not words & expected]
        checks.append(Check("same_person", ASK if different else PASS,
                            "Another name on: " + ", ".join(different) if different else "The names match."))
    if claim.incident_date:
        dates = [(d.requirement.name, d.facts["incident_date"]) for d in documents if d.facts and d.facts.get("incident_date")]
        if dates:
            different = []
            for name, value in dates:
                try:
                    if abs((date.fromisoformat(value) - claim.incident_date).days) > DATE_TOLERANCE_DAYS:
                        different.append(f"{name} ({value})")
                except ValueError:
                    continue
            checks.append(Check("same_date", ASK if different else PASS,
                                "Another date on: " + ", ".join(different) if different else "The dates match."))
    amounts = [float(d.facts["amount"]) for d in documents if d.facts and d.facts.get("amount")]
    if claim.claim_amount and amounts:
        highest = max(amounts)
        checks.append(Check("amount_supported", PASS if float(claim.claim_amount) <= highest else ASK,
                            f"The highest amount on the documents is ₹{highest:,.0f}."))
    return checks


# ---------------------------------------------------------------- verdict
def decide(checks, covered, clauses, missing):
    """covered: yes, no or unclear, from reading the wording. clauses: only those whose quotes were verified."""
    Verdict = ClaimAssessment.Verdict
    effects = {clause["effect"] for clause in clauses}
    if any(check.status == FAIL for check in checks):
        return Verdict.NOT_PAYABLE
    if covered == "no" and "excludes" in effects:
        return Verdict.NOT_PAYABLE
    if missing:
        return Verdict.MORE_INFO
    if covered == "yes" and "covers" in effects and not any(check.status == ASK for check in checks):
        return Verdict.PAYABLE
    return Verdict.PERSON
