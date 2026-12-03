"""What a customer can do to their own policies: apply, renew, change the nominee.

The app's buttons and the voice assistant both come here, so the rules are the same everywhere.
Every change waits for staff approval or is a plain detail; no money moves here.
"""
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import InsuranceProduct, Policy

RENEW_WINDOW_DAYS = 60   # renewal opens this many days before the end date
GRACE_DAYS = 90          # an ended policy can still be renewed for this long
RELATIONS = ("Spouse", "Son", "Daughter", "Father", "Mother", "Brother", "Sister", "Other")


class PolicyError(Exception):
    """A request the rules do not allow. The message is shown or spoken to the customer."""


def days_left(policy):
    return (policy.expiry_date - timezone.localdate()).days


def renewal_of(policy):
    """The renewal already asked for, if any."""
    return Policy.objects.filter(user=policy.user, product=policy.product, status="PENDING_APPROVAL",
                                 start_date=policy.expiry_date + timedelta(days=1)).first()


def can_renew(policy):
    left = days_left(policy)
    return (policy.status in ("ACTIVE", "EXPIRED", "LAPSED") and -GRACE_DAYS <= left <= RENEW_WINDOW_DAYS
            and renewal_of(policy) is None)


def _number():
    return f"BS-{uuid.uuid4().hex[:10].upper()}"


def apply_for(user, product):
    """An application for staff to approve. Connect a payment gateway here."""
    check_apply(user, product)
    today = timezone.localdate()
    return Policy.objects.create(
        user=user, product=product, policy_number=_number(), status="PENDING_APPROVAL",
        start_date=today, expiry_date=today + timedelta(days=365),
        premium_amount=product.base_premium, sum_assured=product.coverage_amount or 500000,
    )


def check_renew(user, policy):
    """Raise PolicyError when this policy cannot be renewed now."""
    if policy.user_id != user.pk:
        raise PolicyError("This is not your policy.")
    if renewal_of(policy):
        raise PolicyError("You have already asked to renew this policy. Our team is checking it.")
    if policy.status not in ("ACTIVE", "EXPIRED", "LAPSED"):
        raise PolicyError("Only an active or ended policy can be renewed.")
    left = days_left(policy)
    if left > RENEW_WINDOW_DAYS:
        opens = policy.expiry_date - timedelta(days=RENEW_WINDOW_DAYS)
        raise PolicyError(f"Renewal opens on {opens:%d %b %Y}, {RENEW_WINDOW_DAYS} days before the policy ends.")
    if left < -GRACE_DAYS:
        raise PolicyError("This policy ended too long ago to renew. Please apply for a new one.")


def check_apply(user, product):
    if not product.is_active:
        raise PolicyError("This plan is not on sale now.")
    if Policy.objects.filter(user=user, product=product, status="PENDING_APPROVAL").exists():
        raise PolicyError("You have already applied for this plan. Our team is checking it.")


@transaction.atomic
def renew(user, policy):
    """Ask for one more year, starting the day after this one ends."""
    check_renew(user, policy)
    start = policy.expiry_date + timedelta(days=1)
    return Policy.objects.create(
        user=user, product=policy.product, policy_number=_number(), status="PENDING_APPROVAL",
        start_date=start, expiry_date=start + timedelta(days=365),
        premium_amount=policy.premium_amount, sum_assured=policy.sum_assured, premium_frequency=policy.premium_frequency,
        nominee_name=policy.nominee_name, nominee_relation=policy.nominee_relation, nominee_age=policy.nominee_age,
    )


def change_nominee(user, policy, name, relation, age):
    if policy.user_id != user.pk:
        raise PolicyError("This is not your policy.")
    if policy.status in ("CANCELLED", "EXPIRED"):
        raise PolicyError("The nominee of an ended policy cannot be changed.")
    name = " ".join(str(name or "").split())
    if not 2 <= len(name) <= 100:
        raise PolicyError("Please say the nominee's full name.")
    relation = next((r for r in RELATIONS if r.lower() == str(relation or "").strip().lower()), "Other")
    try:
        age = int(age)
    except (TypeError, ValueError):
        raise PolicyError("Please say the nominee's age in years.") from None
    if not 0 <= age <= 120:
        raise PolicyError("Please say the nominee's age in years.")
    policy.nominee_name, policy.nominee_relation, policy.nominee_age = name, relation, age
    policy.save(update_fields=["nominee_name", "nominee_relation", "nominee_age"])
    return policy


def find(user, policy_number=None, product_type=None):
    """One of the customer's policies, by number or by kind. PolicyError if it is unclear."""
    policies = Policy.objects.filter(user=user).exclude(status="CANCELLED").select_related("product")
    if policy_number:
        found = policies.filter(policy_number__iexact=policy_number.strip()).first()
        if found:
            return found
    if product_type:
        policies = policies.filter(product__product_type=product_type)
    policies = [p for p in policies if p.status != "PENDING_APPROVAL"]
    if len(policies) == 1:
        return policies[0]
    if not policies:
        raise PolicyError("No such policy was found.")
    raise PolicyError("Which policy? " + ", ".join(f"{p.policy_number} ({p.product.name})" for p in policies))


def product(product_id=None, name=None):
    products = InsuranceProduct.objects.filter(is_active=True)
    found = products.filter(pk=product_id).first() if product_id else None
    if found is None and name:
        found = products.filter(name__icontains=name.strip()).first()
    if found is None:
        raise PolicyError("That plan was not found.")
    return found
