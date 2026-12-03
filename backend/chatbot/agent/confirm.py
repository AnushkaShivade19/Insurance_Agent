"""A yes or a no to a change BimaSakhi asked about, handled without the language model.

When the last answer asked "Shall I go ahead?" about a renewal, a nominee or an application, the next
short reply decides it. Code reads the yes or no and does exactly the change that was read out, so a
model cannot drop it, change it or invent a reason to stop.
"""
import re

from insurance import services as policies
from insurance.models import Policy

YES = {
    "yes", "yeah", "yep", "ok", "okay", "sure", "confirm", "go", "ahead", "proceed", "please", "do", "it", "haan", "han", "haa", "ha",
    "ji", "hoy", "ho", "theek", "thik", "hai", "chalega", "kar", "karo", "do", "de", "आगे", "हाँ", "हां", "हा", "जी", "ठीक", "है", "हो",
    "होय", "करो", "कर", "द्या", "करा", "चालेल", "ஆம்", "சரி", "అవును", "సరే", "ಹೌದು", "ಸರಿ", "അതെ", "ശരി", "হ্যাঁ", "হ্যা", "ঠিক", "আছে",
    "હા", "બરાબર", "ਹਾਂ", "ਠੀਕ", "ହଁ", "ଠିକ", "ہاں", "جی", "ٹھیک", "ہے",
}
NO = {"no", "nope", "cancel", "stop", "dont", "don't", "not", "nahi", "nahin", "na", "mat", "नहीं", "नही", "ना", "मत", "नाही", "नको",
      "இல்லை", "వద్దు", "కాదు", "ಬೇಡ", "ಇಲ್ಲ", "വേണ്ട", "ഇല്ല", "না", "ના", "ਨਹੀਂ", "ନା", "نہیں", "مت"}


def reply_to(text):
    """'yes', 'no', or '' when the message is something else (a new question, a correction)."""
    words = re.findall(r"[\w'ऀ-෿؀-ۿ]+", text.lower())
    if not words or len(words) > 6:
        return ""
    if any(w in NO for w in words):
        return "no"
    return "yes" if all(w in YES for w in words) else ""


def carry_out(user, action):
    """Do the confirmed change. Returns an English sentence for the customer."""
    try:
        if action["do"] == "renew":
            made = policies.renew(user, Policy.objects.get(pk=action["policy"], user=user))
            return f"Done. Your renewal {made.policy_number} is requested from {made.start_date:%d %b %Y}. Our team will approve it."
        if action["do"] == "nominee":
            policy = Policy.objects.get(pk=action["policy"], user=user)
            policies.change_nominee(user, policy, action["name"].title(), action["relation"], action["age"])
            return f"Done. {policy.nominee_name} ({policy.nominee_relation}, {policy.nominee_age}) is now the nominee of {policy.policy_number}."
        if action["do"] == "apply":
            made = policies.apply_for(user, policies.product(action["product"]))
            return f"Done. Your application {made.policy_number} for {made.product.name} is sent. Our team will call you."
    except Policy.DoesNotExist:
        return "That policy was not found, so nothing was changed."
    except policies.PolicyError as error:
        return f"Nothing was changed: {error}"
    return "Nothing was changed."


CANCELLED = "Okay, nothing was changed."
