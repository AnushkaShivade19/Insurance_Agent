"""Bhashini (ULCA). Two calls per task: a config call, then a compute call.

Docs: https://dibd-bhashini.gitbook.io/bhashini-apis/
Open access is for proofs of concept; production use needs a plan from the Bhashini team.
"""
import base64
import hashlib
import re

import requests
from django.conf import settings
from django.core.cache import cache

from core import languages

CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
CONFIG_TTL = 15 * 60
ULCA_CODES = {"od": "or"}  # Bhashini uses the ISO code for Odia
# What its pipeline offers, from its config call on 27 Nov 2026 (in this product's codes).
HEARS = {"en", "hi", "mr", "bn", "gu", "kn", "ml", "od", "pa", "sa", "ta", "te", "ur"}
SPEAKS = {"en", "hi", "mr", "bn", "gu", "kn", "ml", "od", "pa", "ta", "te", "as", "brx", "mni"}
TRANSLATES = {"en", "hi", "mr", "bn", "gu", "kn", "ml", "od", "pa", "ta", "te", "as", "brx", "mni", "ur", "sa",
              "ne", "mai", "gom", "doi", "ks", "sd", "sat"}
BATCH = 25  # sentences in one translation call
AUDIO_FORMATS = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/mpeg": "mp3"}
# Languages where turning spoken numbers into digits was right in live tests (24 Nov 2026). Elsewhere it
# broke amounts ("दीड लाख", 1.5 lakh, became "दीड 100000"), so the customer's own words are kept.
DIGIT_LANGUAGES = {"hi", "gu"}


def available():
    return bool(settings.BHASHINI_USER_ID and settings.BHASHINI_API_KEY)


def supports(operation, language):
    return language in {"transcribe": HEARS, "synthesize": SPEAKS, "translate": TRANSLATES}[operation]


def _code(language):
    short = languages.normalize(language)
    return ULCA_CODES.get(short, short)


def _post(url, **kwargs):
    """Bhashini sometimes drops a connection. A slow answer is not retried: the customer has waited enough."""
    try:
        return requests.post(url, timeout=settings.SPEECH_TIMEOUT, **kwargs)
    except requests.Timeout:
        raise
    except requests.ConnectionError:
        return requests.post(url, timeout=settings.SPEECH_TIMEOUT, **kwargs)


def _cache_key(task, source, target):
    """The account is part of the key, so a new Bhashini key takes effect at once."""
    account = f"{settings.BHASHINI_USER_ID}|{settings.BHASHINI_API_KEY}|{settings.BHASHINI_PIPELINE_ID}"
    return f"bhashini:{hashlib.sha256(account.encode()).hexdigest()[:16]}:{task}:{source}:{target}"


def _config(task, source, target=None):
    """Cached, because the config rarely changes and costs a full round trip."""
    key = _cache_key(task, source, target)
    cached = cache.get(key)
    if cached:
        return cached
    language = {"sourceLanguage": source}
    if target:
        language["targetLanguage"] = target
    response = _post(CONFIG_URL, headers={
        "userID": settings.BHASHINI_USER_ID, "ulcaApiKey": settings.BHASHINI_API_KEY,
    }, json={
        "pipelineTasks": [{"taskType": task, "config": {"language": language}}],
        "pipelineRequestConfig": {"pipelineId": settings.BHASHINI_PIPELINE_ID},
    })
    response.raise_for_status()
    body = response.json()
    endpoint = body["pipelineInferenceAPIEndPoint"]
    config = {
        "url": endpoint["callbackUrl"],
        "header": {endpoint["inferenceApiKey"].get("name", "Authorization"): endpoint["inferenceApiKey"]["value"]},
        "service_id": body["pipelineResponseConfig"][0]["config"][0]["serviceId"],
    }
    cache.set(key, config, CONFIG_TTL)
    return config


def _compute(task, source, data, target=None, extra=None):
    language = {"sourceLanguage": source}
    if target:
        language["targetLanguage"] = target
    for attempt in (1, 2):
        config = _config(task, source, target)
        response = _post(config["url"], headers=config["header"], json={
            "pipelineTasks": [{
                "taskType": task,
                "config": {"language": language, "serviceId": config["service_id"], **(extra or {})},
            }],
            "inputData": data,
        })
        if attempt == 1 and response.status_code in (401, 403):  # the cached compute key has expired
            cache.delete(_cache_key(task, source, target))
            continue
        response.raise_for_status()
        return response.json()["pipelineResponse"][0]


def transcribe(audio, content_type, file_name, language):
    if not language:
        raise ValueError("Bhashini cannot detect the language")
    audio_format = AUDIO_FORMATS.get(content_type.split(";")[0])
    if not audio_format:
        raise ValueError(f"Bhashini cannot read {content_type}")
    code = languages.normalize(language)
    extra = {"audioFormat": audio_format, "postProcessors": (["itn"] if code in DIGIT_LANGUAGES else []) + ["punctuation"]}
    if audio_format == "wav":
        extra["samplingRate"] = 16000  # what the app records
    # Speech goes under "audio". Under "input", where text goes, Bhashini answers 500.
    data = {"audio": [{"audioContent": base64.b64encode(audio).decode()}]}
    return _compute("asr", _code(code), data, extra=extra)["output"][0]["source"] or "", code

 
def synthesize(text, language):
    # Without compression this is a 32-bit WAV, about ten times larger than the MP3.
    result = _compute("tts", _code(language), {"input": [{"source": text}]}, extra={
        "gender": "female", "preProcessors": ["text-normalization"], "postProcessors": ["high-compression"],
    })
    audio = base64.b64decode(result["audio"][0]["audioContent"])
    if not audio:
        raise ValueError("Empty audio")
    return audio, "audio/wav" if audio.startswith(b"RIFF") else "audio/mpeg"


def _tidy(source, translated):
    if not re.search(r"\d, \d", source):  # "40000" comes back as "40, 000" in some languages
        translated = re.sub(r"(?<=\d), (?=\d{3}(?!\d))", ",", translated)
    return translated


def translate_many(texts, source, target):
    """One call for up to BATCH sentences; the answers come back in the same order."""
    out = []
    for start in range(0, len(texts), BATCH):
        part = texts[start:start + BATCH]
        result = _compute("translation", _code(source), {"input": [{"source": t} for t in part]}, target=_code(target))
        out += [_tidy(t, o["target"]) for t, o in zip(part, result["output"])]
    if len(out) != len(texts):
        raise ValueError("Bhashini returned a different number of sentences")
    return out


def translate(text, source, target):
    return translate_many([text], source, target)[0]
