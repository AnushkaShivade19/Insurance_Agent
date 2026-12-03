"""Semantic cache: a public question asked again in other words gets the saved answer at once.

Only questions about insurance in general (INFO, GENERAL) are cached, and only answers given to guests are
saved, so no answer ever carries someone's own policies or claims. A saved answer is used again when
  - it is in the same language, about the same kind of insurance, with the same intent,
  - the knowledge base has not changed since (its version is part of the key),
  - it has not expired (SEMANTIC_CACHE_TTL_HOURS), and
  - the question means the same: cosine similarity of the embeddings >= SEMANTIC_CACHE_THRESHOLD.
Without an embedding model only exactly the same question (after normalising) matches.
"""
import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache as django_cache
from django.db.models import Count, F, Max
from django.utils import timezone

from knowledge import embeddings

from .models import AnswerCache

logger = logging.getLogger(__name__)

ELIGIBLE = {"INFO", "GENERAL"}
CANDIDATES = 400  # newest saved answers compared per question


@dataclass
class Lookup:
    hit: AnswerCache = None
    vector: list = None
    similarity: float = 0.0


def enabled():
    return settings.SEMANTIC_CACHE_ENABLED


def eligible(intent, ctx):
    return enabled() and intent in ELIGIBLE and not ctx.pending


def normalise(query):
    return re.sub(r"[^\w ]+", "", re.sub(r"\s+", " ", query.lower())).strip()


def _key(query):
    return hashlib.sha256(normalise(query).encode()).hexdigest()


def knowledge_version():
    """Changes whenever a passage is added, removed or re-embedded."""
    from knowledge.models import KnowledgeChunk

    version = django_cache.get("kb-version")
    if version is None:
        found = KnowledgeChunk.objects.aggregate(n=Count("id"), last=Max("id"), changed=Max("updated_at"))
        changed = found["changed"].strftime("%Y%m%d%H%M%S") if found["changed"] else "0"
        version = f"{found['n']}-{found['last'] or 0}-{changed}"
        django_cache.set("kb-version", version, 300)
    return version


def _vector(query):
    if not embeddings.available():
        return None
    try:
        return embeddings.embed_query(query)
    except Exception as error:  # no cache is better than no answer
        logger.warning("Cache embedding failed: %s", str(error)[:200])
        return None


def lookup(query, language, intent, product_type=""):
    """The saved answer to a question that means the same, if there is one."""
    vector = _vector(query)
    fresh = AnswerCache.objects.filter(language=language, intent=intent, product_type=product_type or "",
                                       knowledge_version=knowledge_version(), expires_at__gt=timezone.now())
    best, best_score = None, 0.0
    if vector is not None:
        model = embeddings.model_id()
        for entry in fresh.filter(embedding_model=model).order_by("-created_at")[:CANDIDATES]:
            score = sum(a * b for a, b in zip(vector, entry.embedding or []))
            if score > best_score:
                best, best_score = entry, score
        if best_score < settings.SEMANTIC_CACHE_THRESHOLD:
            best = None
    if best is None:
        best = fresh.filter(key=_key(query)).order_by("-created_at").first()
        best_score = 1.0 if best else best_score
    if best:
        AnswerCache.objects.filter(pk=best.pk).update(hits=F("hits") + 1, last_hit_at=timezone.now())
    return Lookup(best, vector, round(best_score, 4))


def store(query, vector, language, intent, product_type, answer, cards, sources):
    AnswerCache.objects.create(
        query=query, key=_key(query), language=language, intent=intent, product_type=product_type or "",
        knowledge_version=knowledge_version(), embedding=vector,
        embedding_model=embeddings.model_id() if vector is not None else "",
        answer=answer, cards=cards, sources=sources,
        expires_at=timezone.now() + timedelta(hours=settings.SEMANTIC_CACHE_TTL_HOURS))


def clear():
    """After the knowledge base or the prompts change in a way the version cannot see."""
    django_cache.delete("kb-version")
    return AnswerCache.objects.all().delete()[0]
