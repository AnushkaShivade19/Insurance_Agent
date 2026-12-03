"""Stores how each answer was made (TurnTrace). The evals app judges and summarises them."""
import logging

from .models import TurnTrace

logger = logging.getLogger(__name__)

EVIDENCE_CHARS = 8000


def record(message, *, channel, question, search_query, language, intent, logged_in, latency_ms, calls,
           cache, cache_similarity, guardrails, sources, evidence, checks):
    """Store how an answer was made. Never raises: a failed trace must not lose the customer's answer."""
    try:
        return TurnTrace.objects.create(
            message=message, channel=channel, question=question[:4000], search_query=search_query[:2000],
            language=language, intent=intent, logged_in=logged_in, latency_ms=latency_ms,
            models_used=calls.calls, tokens=calls.tokens, cache=cache, cache_similarity=cache_similarity,
            guardrails=guardrails, sources=sources, evidence=evidence[:EVIDENCE_CHARS], checks=checks)
    except Exception:
        logger.exception("Could not store the trace of message %s", message.pk)
        return None
