"""Speech with fallbacks: each provider is tried in the order set in settings."""
import hashlib
import logging
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from core import languages

from .providers import bhashini, edge, groq, sarvam

logger = logging.getLogger(__name__)

PROVIDERS = {"sarvam": sarvam, "bhashini": bhashini, "edge": edge, "groq": groq}
MAX_SPOKEN_CHARS = 1200
AUDIO_CACHE_SECONDS = 24 * 3600


class SpeechUnavailable(Exception):
    """No provider could do the job. The browser falls back to its own voice features."""


@dataclass
class Audio:
    data: bytes
    content_type: str
    provider: str


def _usable(names, operation, language=None):
    """Providers that are set up, in order. With a language, only those that handle it."""
    for name in names:
        provider = PROVIDERS.get(name)
        if provider and hasattr(provider, operation) and provider.available():
            if language is None or provider.supports(operation, languages.normalize(language)):
                yield name, provider


def can_transcribe(language=None):
    return any(True for _ in _usable(settings.SPEECH_STT_PROVIDERS, "transcribe", language))


def can_speak(language):
    return any(True for _ in _usable(settings.SPEECH_TTS_PROVIDERS, "synthesize", language))


def transcribe(audio, content_type, file_name, language):
    """Return (text, language_code). The text is empty when a provider answered but heard no words."""
    heard = None
    for name, provider in _usable(settings.SPEECH_STT_PROVIDERS, "transcribe", language or None):
        try:
            text, detected = provider.transcribe(audio, content_type, file_name, language)
        except Exception as error:
            logger.warning("%s speech-to-text failed: %s", name, error)
            continue
        heard = text.strip(), detected
        if heard[0]:
            return heard
    if heard is None:
        raise SpeechUnavailable
    return heard


# Whisper hears these big languages in their smaller neighbours: Punjabi as Hindi, Odia as Nepali.
# When the customer was already speaking one of the neighbours, their language is kept.
CLOSE = {
    "hi": {"pa", "mr", "ur", "gu", "mai", "doi", "brx", "gom", "sa", "ne", "od", "bn", "as", "sd", "ks"},
    "ne": {"od", "mai", "hi", "as", "bn", "brx"},
    "ur": {"hi", "pa", "ks", "sd"},
    "bn": {"as", "mni"},
}


def choose_language(detected, hint):
    if hint not in languages.LANGUAGES:
        hint = ""
    if not detected:
        return hint or None
    if hint and hint != "en" and hint in CLOSE.get(detected, ()):
        return hint
    return detected


def listen(audio, content_type, file_name, hint=None):
    """Transcribe speech in whatever language it is. Return (text, language code).

    Whisper names the language, then the best provider for it writes the words, and the script of
    those words has the last say (it tells Hindi from Marathi, for one).
    """
    detected, rough = "", ""
    if groq.available():
        try:
            detected, rough = groq.detect(audio, content_type, file_name)
        except Exception as error:
            logger.warning("Language detection failed: %s", error)
    language = choose_language(detected, hint)
    try:
        text, code = transcribe(audio, content_type, file_name, language)
    except SpeechUnavailable:
        if rough:
            return rough, detected
        raise
    language = language or code
    return text, (languages.language_of(text, language) or language) if text else language


def speakable(text):
    """Remove markup and cut at a sentence end, so the voice does not read symbols or run on."""
    text = re.sub(r"<[^>]+>|https?://\S+", " ", text)
    text = re.sub(r"[*#_`>|~]|^\s*[-•]\s+", " ", text, flags=re.MULTILINE)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= MAX_SPOKEN_CHARS:
        return text
    cut = text[:MAX_SPOKEN_CHARS]
    end = max(cut.rfind(mark) for mark in (". ", "। ", "? ", "! "))
    return cut[:end + 1] if end > MAX_SPOKEN_CHARS // 2 else cut


def synthesize(text, language):
    text = speakable(text)
    if not text:
        raise SpeechUnavailable
    key = "tts:" + hashlib.sha256(f"{language}|{text}".encode()).hexdigest()
    cached = cache.get(key)
    if cached:
        return cached
    for name, provider in _usable(settings.SPEECH_TTS_PROVIDERS, "synthesize", language):
        try:
            data, content_type = provider.synthesize(text, language)
        except Exception as error:
            logger.warning("%s text-to-speech failed: %s", name, error)
            continue
        audio = Audio(data, content_type, name)
        cache.set(key, audio, AUDIO_CACHE_SECONDS)
        return audio
    raise SpeechUnavailable


def translate(text, source, target):
    """Return the translation, or None when no provider is set up or all fail."""
    found = translate_many([text], source, target)
    return found[0] if found else None


def translate_many(texts, source, target):
    """Translate several sentences in one go. None when no provider could."""
    for name, provider in _usable(("bhashini", "sarvam"), "translate", target):
        if not provider.supports("translate", languages.normalize(source)):
            continue
        try:
            if hasattr(provider, "translate_many"):
                return provider.translate_many(texts, source, target)
            return [provider.translate(text, source, target) for text in texts]
        except Exception as error:
            logger.warning("%s translation failed: %s", name, error)
    return None
