import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_claim_notification(user, claim):
    """Email and SMS confirmation. Each channel fails on its own."""
    message = (
        f"Namaste {user.first_name or user.username}! Your claim #{claim.id} for "
        f"{claim.policy.product.name} (Rs. {claim.claim_amount}) has been received. "
        "We are checking your documents."
    )
    if user.email:
        try:
            send_mail(f"Claim received: #{claim.id}", message, settings.DEFAULT_FROM_EMAIL, [user.email])
        except Exception:
            logger.exception("Claim email failed")

    profile = getattr(user, 'profile', None)
    phone = to_e164(profile.phone_number if profile else '')
    if phone and all((settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN, settings.TWILIO_PHONE_NUMBER)):
        try:
            from twilio.rest import Client
            Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN).messages.create(
                body=message, from_=settings.TWILIO_PHONE_NUMBER, to=phone)
        except Exception:
            logger.exception("Claim SMS failed")


def to_e164(number):
    digits = ''.join(c for c in (number or '') if c.isdigit())
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith('91'):
        return f"+{digits}"
    return ''
