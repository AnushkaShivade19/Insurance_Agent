"""Storing, judging and summarising the quality of every answer."""
import logging
from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone
from pydantic import BaseModel, Field

from chatbot.models import TurnTrace
from core import llm

logger = logging.getLogger(__name__)

JUDGED_INTENTS = ("INFO", "POLICY", "RECOMMEND", "CLAIM", "CLAIM_STATUS", "GENERAL")


# ---------------------------------------------------------------- judge
JUDGE_PROMPT = """You check answers given by an insurance assistant for rural India. Score strictly.

faithfulness (1-5): does the answer state only what the EVIDENCE supports? Facts about plans, amounts, cover, dates,
documents and insurers must come from the evidence. General advice clearly marked as general is fine.
5 = everything supported, 3 = one unsupported detail, 1 = mostly invented. If there is no evidence and the answer
gives no specific facts, score 5.
relevance (1-5): does it answer what was asked, in the language asked? 5 = fully, 1 = not at all.

QUESTION
{question}

EVIDENCE (search results and tool output)
{evidence}

ANSWER
{answer}"""


class Score(BaseModel):
    faithfulness: int = Field(ge=1, le=5)
    relevance: int = Field(ge=1, le=5)
    reason: str = Field(description="One sentence: the main problem, or 'fine'")


def judge(trace):
    """Score one answer with the larger model (LLM as judge). Scores are stored from 0 to 1."""
    judge_llm = llm.judge_llm().with_structured_output(Score)
    question = trace.search_query or trace.question
    score = judge_llm.invoke(JUDGE_PROMPT.format(
        question=question, evidence=trace.evidence or "(none)", answer=trace.message.content))
    trace.faithfulness = round((score.faithfulness - 1) / 4, 3)
    trace.relevance = round((score.relevance - 1) / 4, 3)
    trace.judge_reason = score.reason[:500]
    trace.judge_model = (llm.models("agent") or [("unknown", "")])[0][0]
    trace.judged_at = timezone.now()
    trace.save(update_fields=["faithfulness", "relevance", "judge_reason", "judge_model", "judged_at"])
    return trace


def unjudged(limit=50):
    """Answers worth judging: real answers (not the cache, greetings or refusals) not judged yet."""
    return (TurnTrace.objects.filter(judged_at__isnull=True, intent__in=JUDGED_INTENTS)
            .exclude(cache="hit").select_related("message").order_by("-created_at")[:limit])


# ---------------------------------------------------------------- summary
def summary(days=7):
    since = timezone.now() - timedelta(days=days)
    traces = TurnTrace.objects.filter(created_at__gte=since)
    totals = traces.aggregate(
        turns=Count("id"), latency=Avg("latency_ms"), tokens=Avg("tokens"),
        faithfulness=Avg("faithfulness"), relevance=Avg("relevance"),
        judged=Count("id", filter=Q(judged_at__isnull=False)),
        cache_hits=Count("id", filter=Q(cache="hit")),
        cache_eligible=Count("id", filter=Q(cache__in=["hit", "miss", "stored"])),
        helpful=Count("id", filter=Q(feedback=1)), unhelpful=Count("id", filter=Q(feedback=-1)),
    )
    # Flags and model calls are JSON lists: counted here, the same on SQLite and PostgreSQL.
    guardrails, models_used = {}, {}
    for flags, calls in traces.values_list("guardrails", "models_used"):
        for flag in flags or []:
            guardrails[flag] = guardrails.get(flag, 0) + 1
        for call in calls or []:
            entry = models_used.setdefault(call.get("model", "unknown"), {"calls": 0, "failed": 0, "ms": 0})
            entry["calls"] += 1
            entry["failed"] += 0 if call.get("ok") else 1
            entry["ms"] += call.get("ms", 0)
    for entry in models_used.values():
        entry["avg_ms"] = round(entry.pop("ms") / entry["calls"]) if entry["calls"] else 0
    by_intent = list(traces.values("intent").annotate(turns=Count("id"), latency=Avg("latency_ms"),
                                                      faithfulness=Avg("faithfulness")).order_by("-turns"))
    eligible = totals.pop("cache_eligible") or 0
    totals["blocked"] = guardrails.get("prompt_injection", 0)
    return {
        "days": days, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in totals.items()},
        "cache_hit_rate": round(totals["cache_hits"] / eligible, 3) if eligible else None,
        "guardrails": guardrails, "models": models_used, "by_intent": by_intent,
    }

