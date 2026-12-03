"""Groq's hosted Whisper: tells which language someone is speaking, so they never have to choose.

Whisper large v3 named the language rightly in 9 of 11 test recordings (27 Nov 2026). It took Punjabi
for Hindi and Odia, which it does not know, for Nepali, and its own text is often in the wrong script.
So it only decides the language; Bhashini or Sarvam then write down the words.
"""
import requests
from django.conf import settings

from core import languages

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3"  # the turbo model mixed up most Indian languages
# Languages Whisper knows, in this product's codes.
HEARS = {"en", "hi", "mr", "bn", "te", "ta", "gu", "ur", "kn", "ml", "pa", "as", "ne", "sa", "sd"}
NAMES = {"panjabi": "pa", "punjabi": "pa", "bangla": "bn", "oriya": "od"}


def _key():
    return (getattr(settings, "LLM_KEYS", {}) or {}).get("groq", "")


def available():
    return bool(_key())


def supports(operation, language):
    return operation == "transcribe" and language in HEARS


def _call(audio, content_type, file_name, language=None):
    data = {"model": MODEL, "response_format": "verbose_json", "temperature": "0"}
    if language:
        data["language"] = languages.normalize(language)
    response = requests.post(URL, headers={"Authorization": f"Bearer {_key()}"}, data=data,
                             files={"file": (file_name, audio, content_type)}, timeout=settings.SPEECH_TIMEOUT)
    response.raise_for_status()
    return response.json()


def code_of(name):
    """Whisper names languages in English: "Hindi", "Nepali (macrolanguage)"."""
    name = (name or "").split("(")[0].strip().lower()
    return NAMES.get(name) or languages.from_model(name)


def detect(audio, content_type, file_name):
    """(language code or "", Whisper's own text)."""
    body = _call(audio, content_type, file_name)
    return code_of(body.get("language")), (body.get("text") or "").strip()


def transcribe(audio, content_type, file_name, language):
    body = _call(audio, content_type, file_name, language)
    return (body.get("text") or "").strip(), code_of(body.get("language")) or languages.normalize(language)
