from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from chatbot import services as chat
from chatbot.models import TurnTrace
from core.rbac import Allowed

from . import services
from .models import EvalRun


class FeedbackInput(serializers.Serializer):
    message = serializers.IntegerField()
    rating = serializers.ChoiceField(choices=[1, -1])
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class FeedbackView(APIView):
    """Thumbs up or down on one of Sakhi's answers, only in the visitor's own conversation."""
    permission_classes = [AllowAny]

    def post(self, request):
        data = FeedbackInput(data=request.data)
        data.is_valid(raise_exception=True)
        conversation = chat.current_conversation(request)
        trace = TurnTrace.objects.filter(message_id=data.validated_data["message"],
                                         message__conversation=conversation).first() if conversation else None
        if trace is None:
            return Response({"error": "not_found"}, status=404)
        trace.feedback = data.validated_data["rating"]
        trace.feedback_note = data.validated_data.get("note", "")
        trace.feedback_at = timezone.now()
        trace.save(update_fields=["feedback", "feedback_note", "feedback_at"])
        return Response({"status": "ok"})


class SummaryView(APIView):
    """Quality of the last days' answers: latency, tokens, cache, guardrails, judge scores, feedback, per model."""
    permission_classes = [Allowed("evals.view")]

    def get(self, request):
        days = max(1, min(int(request.GET.get("days", 7) or 7), 90))
        runs = [{"id": r.pk, "started_at": r.started_at, "label": r.label, "passed": r.passed, "total": r.total,
                 "avg_faithfulness": r.avg_faithfulness, "avg_relevance": r.avg_relevance} for r in EvalRun.objects.all()[:10]]
        return Response({**services.summary(days), "eval_runs": runs})


class TraceListView(APIView):
    permission_classes = [Allowed("evals.view")]

    def get(self, request):
        traces = TurnTrace.objects.select_related("message")[:min(int(request.GET.get("limit", 50) or 50), 200)]
        return Response([{
            "id": t.pk, "created_at": t.created_at, "channel": t.channel, "language": t.language, "intent": t.intent,
            "question": t.question, "answer": t.message.content, "latency_ms": t.latency_ms, "tokens": t.tokens,
            "models": t.models_used, "cache": t.cache, "guardrails": t.guardrails, "checks": t.checks,
            "faithfulness": t.faithfulness, "relevance": t.relevance, "judge_reason": t.judge_reason, "feedback": t.feedback,
        } for t in traces])
