"""Sarvam AI. One key covers speech to text, text to speech and translation.

Docs: https://docs.sarvam.ai/api-reference-docs/speech-to-text/transcribe
      https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert
"""
import base64
import json

import requests
from django.conf import settings

from core import languages

BASE_URL = "https://api.sarvam.ai"
TTS_MAX_CHARS = 2500
TRANSLATE_MAX_CHARS = 1000
# Words the recogniser should expect in this product.
KEYTERMS = ["BimaSakhi", "premium", "sum assured", "claim", "nominee", "policy", "FIR", "cashless"]


# Voice and translation: the 10 big Indian languages and English.
LANGUAGES = {"en", "hi", "bn", "gu", "kn", "ml", "mr", "od", "pa", "ta", "te"}
# Saaras v3 and v4 hear all 22 scheduled languages and English (docs, 27 Nov 2026). Konkani is "kok-IN" there.
HEARS = {"en", "hi", "mr", "bn", "te", "ta", "gu", "ur", "kn", "od", "ml", "pa", "as", "mai", "sat", "ks", "ne",
         "gom", "sd", "doi", "mni", "brx", "sa"}


def available():
    return bool(settings.SARVAM_API_KEY)


def supports(operation, language):
    if operation == "transcribe" and settings.SARVAM_STT_MODEL.startswith("saaras:"):
        return language in HEARS
    return language in LANGUAGES


def _headers():
    return {"api-subscription-key": settings.SARVAM_API_KEY}


def transcribe(audio, content_type, file_name, language):
    data = {
        "model": settings.SARVAM_STT_MODEL,
        "mode": "transcribe",
        "language_code": languages.get(language).bcp47 if language else "unknown",
    }
    if settings.SARVAM_STT_MODEL == "saaras:v4":  # only v4 takes words to listen for
        data["keyterms"] = json.dumps(KEYTERMS)
    response = requests.post(
        f"{BASE_URL}/speech-to-text", headers=_headers(), data=data,
        files={"file": (file_name, audio, content_type)}, timeout=settings.SPEECH_TIMEOUT,
    )
    response.raise_for_status()
    body = response.json()
    return body["transcript"], languages.normalize(body.get("language_code") or language)


def synthesize(text, language):
    payload = {
        "text": text[:TTS_MAX_CHARS],
        "language_code": languages.get(language).bcp47,
        "model": settings.SARVAM_TTS_MODEL,
        "output_audio_codec": "mp3",
        "speech_sample_rate": 22050,
    }
    if settings.SARVAM_TTS_SPEAKER:
        payload["speaker"] = settings.SARVAM_TTS_SPEAKER
    response = requests.post(
        f"{BASE_URL}/text-to-speech", headers=_headers(), json=payload, timeout=settings.SPEECH_TIMEOUT)
    response.raise_for_status()
    return base64.b64decode(response.json()["audios"][0]), "audio/mpeg"


def translate(text, source, target):
    if len(text) > TRANSLATE_MAX_CHARS:
        raise ValueError("Text is too long to translate in one call")
    response = requests.post(f"{BASE_URL}/translate", headers=_headers(), timeout=settings.SPEECH_TIMEOUT, json={
        "input": text,
        "source_language_code": languages.get(source).bcp47,
        "target_language_code": languages.get(target).bcp47,
    })
    response.raise_for_status()
    return response.json()["translated_text"]
