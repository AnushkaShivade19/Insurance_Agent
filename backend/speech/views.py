import json

from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_POST

from core.languages import normalize
from core.ratelimit import is_limited

from . import services
from .audio import to_wav

WAV_TYPES = {"audio/wav", "audio/x-wav", "audio/wave"}

MAX_AUDIO_BYTES = 4 * 1024 * 1024  # about the 30 seconds the providers accept
MAX_TEXT_CHARS = 4000


@require_POST
def transcribe_view(request):
    if is_limited(request, "stt", 20):
        return JsonResponse({"error": "rate_limited"}, status=429)
    upload = request.FILES.get("audio")
    if upload is None or not 0 < upload.size <= MAX_AUDIO_BYTES:
        return JsonResponse({"error": "bad_audio"}, status=400)
    content_type = (upload.content_type or "").split(";")[0]
    if not content_type.startswith(("audio/", "video/webm", "video/mp4")):
        return JsonResponse({"error": "bad_audio"}, status=400)
    requested = request.POST.get("language")
    data, name = upload.read(), upload.name or "speech.webm"
    if content_type not in WAV_TYPES:  # phones record M4A or AAC; every provider reads WAV
        try:
            data, content_type, name = to_wav(data), "audio/wav", "speech.wav"
        except Exception:
            return JsonResponse({"error": "bad_audio"}, status=400)
    try:
        if requested == "auto":  # the app does not know the language: work it out from the voice
            hint = request.POST.get("hint")
            text, language = services.listen(data, content_type, name, normalize(hint) if hint else None)
        else:
            text, language = services.transcribe(
                data, content_type, name,
                normalize(requested) if requested else None)
    except services.SpeechUnavailable:
        return JsonResponse({"error": "unavailable"}, status=503)
    return JsonResponse({"text": text, "language": language})


@require_POST
def synthesize_view(request):
    if is_limited(request, "tts", 40):
        return JsonResponse({"error": "rate_limited"}, status=429)
    try:
        body = json.loads(request.body)
        text, language = str(body["text"]), normalize(body.get("language"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({"error": "bad_request"}, status=400)
    if not text.strip() or len(text) > MAX_TEXT_CHARS:
        return JsonResponse({"error": "bad_request"}, status=400)
    try:
        audio = services.synthesize(text, language)
    except services.SpeechUnavailable:
        return JsonResponse({"error": "unavailable"}, status=503)
    response = HttpResponse(audio.data, content_type=audio.content_type)
    response["X-Speech-Provider"] = audio.provider
    return response
