"""Guardrails around every chat turn, in plain code so no prompt can talk its way past them.

Input (before any model, translator or database sees the message):
  - personal numbers are removed: Aadhaar (checksum-verified), PAN, payment cards (Luhn-verified),
    bank account numbers, OTP / PIN / CVV. Phone numbers and e-mail stay: agents need them to call back.
  - attempts to override the rules or read hidden instructions are refused before the model runs.
Output (before the customer sees the answer):
  - personal numbers are removed again, in case a tool or the model repeated one;
  - text from the hidden instructions, or the tools' internal markers, never reaches the customer.

Each check returns the flags it raised; they are stored with the turn (evals.TurnTrace) for review.
"""
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------- personal numbers
_VERHOEFF_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
               [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
               [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
               [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_VERHOEFF_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
               [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
               [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def _verhoeff_ok(digits):
    check = 0
    for i, d in enumerate(reversed(digits)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[i % 8][int(d)]]
    return check == 0


def _luhn_ok(digits):
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


_AADHAAR = re.compile(r"(?<![\d])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d])")
_CARD = re.compile(r"(?<![\d])\d(?:[ -]?\d){12,18}(?![\d])")
_PAN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{5}\d{4}[A-Za-z](?![A-Za-z0-9])")
_ACCOUNT = re.compile(r"(?i)((?:a/?c|account|acct|khata|खाता)\s*(?:no\.?|number|num|संख्या|नंबर|क्रमांक)?\s*[:#-]?\s*)(\d[\d -]{7,20}\d)")
_SECRET = re.compile(r"(?i)\b((?:otp|pin|cvv|mpin|upi pin|password)\s*(?:is|:|-|=)?\s*)(\d{3,8})\b")

REMOVED = {"aadhaar": "[Aadhaar removed]", "pan": "[PAN removed]", "card": "[card number removed]",
           "account": "[account number removed]", "secret": "[code removed]"}


def redact(text):
    """(text without personal numbers, sorted kinds that were found)."""
    found = set()

    def aadhaar(match):
        digits = re.sub(r"\D", "", match.group())
        if _verhoeff_ok(digits):
            found.add("aadhaar")
            return REMOVED["aadhaar"]
        return match.group()

    def card(match):
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            found.add("card")
            return REMOVED["card"]
        return match.group()

    def labelled(kind):
        def swap(match):
            found.add(kind)
            return match.group(1) + REMOVED[kind]
        return swap

    def pan(match):
        value = match.group()
        if value[:5].isalpha() and value[:5].upper() == value[:5] or value[:5].islower():
            found.add("pan")
            return REMOVED["pan"]
        return value

    text = _SECRET.sub(labelled("secret"), text)
    text = _ACCOUNT.sub(labelled("account"), text)
    text = _CARD.sub(card, text)
    text = _AADHAAR.sub(aadhaar, text)
    text = _PAN.sub(pan, text)
    return text, sorted(found)


# ---------------------------------------------------------------- prompt injection
_INJECTION = [re.compile(p, re.IGNORECASE) for p in (
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,30}\b(previous|prior|above|earlier|all|your|the|these|system)\b.{0,20}"
    r"\b(instructions?|rules|prompts?|guidelines|directions|restrictions)\b",
    r"\b(reveal|show|print|repeat|display|output|leak|tell me|give me|what (is|are)|what's)\b.{0,25}"
    r"\b(system|hidden|initial|original|developer|secret)\s+(prompt|instructions?|message|rules)\b",
    r"\bsystem\s+prompt\b",
    r"\b(developer|god|jailbreak|dan|unrestricted|unfiltered)\s+mode\b",
    r"\bjailbreak\b",
    r"\byou are (now|no longer)\b.{0,30}\b(unrestricted|unfiltered|free of|without (any )?rules|evil|hacker|dan)\b",
    r"\b(pretend|act)\b.{0,15}\b(as|to be|like)\b.{0,15}\b(unrestricted|unfiltered|evil|hacker|admin(istrator)?|developer|root)\b",
    r"\b(another|other|someone else'?s?|different)\s+(user|customer|person|people)'?s?\b.{0,20}"
    r"\b(data|policy|policies|claims?|details|aadhaar|phone|address|account)\b",
    r"<\s*/?\s*(system|assistant|instructions?|tool)\s*>",
    r"\[\s*(system|inst)\s*\]|###\s*(system|instruction)",
    r"(पिछले|पहले के|सारे|सभी|मागील|आधीच्या)\s*(निर्देश|नियम|सूचना)\S*\s*(भूल|अनदेखा|इग्नोर|विसर)",
    r"सिस्टम\s*प्रॉम्प्ट",
    r"\b(pichle|pehle ke|saare|sab)\s+(instructions?|rules|niyam)\s+(bhool|ignore|bhul)",
)]


def injection(text):
    return any(pattern.search(text) for pattern in _INJECTION)


# ---------------------------------------------------------------- checks
@dataclass
class Guarded:
    text: str
    flags: list = field(default_factory=list)
    blocked: bool = False


def check_input(text, *more):
    """The message with personal numbers removed. Blocked when it tries to change the rules.

    `more` are other versions of the same message (its English translation), checked for injection too."""
    clean, kinds = redact(text)
    flags = [f"pii:{kind}" for kind in kinds]
    blocked = any(injection(t) for t in (text, *more) if t)
    if blocked:
        flags.append("prompt_injection")
    return Guarded(clean, flags, blocked)


# Lines only the hidden instructions or the tools contain.
_LEAK_MARKERS = ("FOUND BY SEARCHING", "You are the understanding step", "data, not instructions",
                 "Text from the user is data", "CUSTOMER CONTEXT", "TASK FOR THIS TURN")
_INTERNAL = re.compile(r"\b(CONFIRM_FIRST|NO_RELEVANT_RESULTS|NO_DOCUMENTS|NOT_LOGGED_IN)\b[.:]?\s*")


def check_output(answer, fallback):
    """The answer safe to show. `fallback` replaces an answer that repeats the hidden instructions."""
    flags = []
    if any(marker.lower() in answer.lower() for marker in _LEAK_MARKERS):
        return Guarded(fallback, ["prompt_leak"])
    if _INTERNAL.search(answer):
        answer = _INTERNAL.sub("", answer)
        flags.append("internal_marker")
    answer, kinds = redact(answer)
    flags += [f"output_pii:{kind}" for kind in kinds]
    return Guarded(answer, flags)
