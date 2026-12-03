import json

from django.conf import settings
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_GET, require_POST

from core.languages import normalize
from core.ratelimit import is_limited

from . import services


@require_POST
def message_view(request):
    """One chat turn, streamed as newline-delimited JSON so slow networks see progress."""
    if is_limited(request, "chat", settings.CHAT_RATE_LIMIT_PER_MINUTE):
        return JsonResponse({"error": "rate_limited"}, status=429)
    try:
        body = json.loads(request.body)
    except ValueError:
        body = None
    text = str(body.get("message", "")).strip() if isinstance(body, dict) else ""
    if not text or len(text) > settings.CHAT_MAX_MESSAGE_CHARS:
        return JsonResponse({"error": "bad_message"}, status=400)
    language = normalize(body.get("language") or request.session.get("language"))

    # Session work happens here: once streaming starts the session is already saved.
    conversation = services.get_conversation(request)
    events = services.run_turn(conversation, request.user, text, language)
    response = StreamingHttpResponse(
        (json.dumps(event, ensure_ascii=False, default=str) + "\n" for event in events),
        content_type="application/x-ndjson; charset=utf-8",
    )
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"
    return response


@require_GET
def history_view(request):
    """Text only: cards are rebuilt when the customer asks again, so they never show old claim state."""
    conversation = services.current_conversation(request)
    messages = conversation.messages.order_by("-created_at", "-id")[:30] if conversation else []
    return JsonResponse({"messages": [
        {"id": m.pk, "role": m.role, "text": m.content, "language": m.metadata.get("language", "")}
        for m in list(messages)[::-1]
    ]})


@require_POST
def reset_view(request):
    services.reset_conversation(request)
    return JsonResponse({"status": "ok"})
