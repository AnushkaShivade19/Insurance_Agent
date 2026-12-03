"""Hybrid retrieval: keyword (BM25) and vector scores, combined by rank."""
import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor
from collections import Counter, defaultdict
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Max

from knowledge.models import KnowledgeChunk

from . import embeddings, vectors

logger = logging.getLogger(__name__)

PAUSE_KEY = "vectors:paused"
PAUSE_SECONDS = 600
RRF_K = 60            # standard constant for reciprocal rank fusion
MIN_SIMILARITY = 0.45  # below this a vector match is treated as unrelated
MIN_KEYWORD_SHARE = 0.34  # share of query words a keyword-only match must contain
SYNONYM_WEIGHT = 0.3  # a synonym counts less than the customer's own word (chosen with evaluate_search)
STOPWORDS = set(
    "a an and are as at be by can do does for from get has have how i in is it me my of on or any if am there "
    "should that the their this to was what when where which who why will with you your about tell "
    "policy policies insurance".split()
)
# Customers and policy documents use different words for the same thing. Each line is one group.
SYNONYMS = """
cow buffalo bull bullock calf cattle livestock animal
goat sheep
die died death dead
bike motorcycle scooter two-wheeler wheeler
car vehicle motor
tractor agricultural
house home building dwelling griha
shop business
farmer kisan cultivator
field farm crop
rain rainfall flood inundation
drought dry deficit
hail hailstorm
stolen theft burglary
hospital hospitalisation hospitalization inpatient
illness disease sickness
pregnancy maternity delivery
existing pre-existing ped
wait waiting
pay payout indemnity compensation
price cost premium
old senior age
accident accidental
doctor practitioner
veterinary vet
exclude excluded exclusion not-covered
cancel cancellation refund surrender
report notify notification inform intimate intimation
deadline hours days
nominee beneficiary
suicide self-injury
""".strip()


@dataclass
class Hit:
    chunk: KnowledgeChunk
    score: float
    similarity: float | None


@dataclass
class _Corpus:
    version: tuple
    chunks: list
    lengths: list
    postings: dict  # word -> {chunk index: count}
    average_length: float


_corpus: _Corpus | None = None


def tokenize(text):
    words = []
    for word in re.findall(r"\w+", text.lower()):
        if word in STOPWORDS:
            continue
        # Light stemming, so "claims" meets "claim".
        words.append(word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word)
    return words


def _groups():
    found = defaultdict(set)
    for line in SYNONYMS.splitlines():
        group = set(tokenize(line))
        for word in group:
            found[word] |= group - {word}
    return found


_SYNONYMS = _groups()


def _load():
    """Keep the corpus in memory and reload it only when a chunk changes."""
    global _corpus
    stats = KnowledgeChunk.objects.aggregate(n=Count("pk"), latest=Max("updated_at"), top=Max("pk"))
    version = (stats["n"], stats["latest"], stats["top"])
    if _corpus is None or _corpus.version != version:
        rows = KnowledgeChunk.objects.order_by("pk")
        chunks = list(rows.defer("embedding") if vectors.on_postgres() else rows)  # pgvector holds them there
        postings, lengths = defaultdict(dict), []
        for index, chunk in enumerate(chunks):
            counts = Counter(tokenize(f"{chunk.title} {chunk.title} {chunk.text}"))
            lengths.append(sum(counts.values()))
            for word, count in counts.items():
                postings[word][index] = count
        average = sum(lengths) / len(lengths) if lengths else 1.0
        _corpus = _Corpus(version, chunks, lengths, dict(postings), average or 1.0)
    return _corpus


def keyword_scores(corpus, query, allowed=None):
    """BM25 with synonyms. Returns {index: (score, share of query words present)}."""
    words = set(tokenize(query))
    total = len(corpus.chunks)
    best = defaultdict(dict)  # chunk -> {query word: its best score}

    def add(word, weight, asked):
        found = corpus.postings.get(word, {})
        idf = math.log(1 + (total - len(found) + 0.5) / (len(found) + 0.5))
        for index, tf in found.items():
            if allowed is not None and index not in allowed:
                continue
            length = corpus.lengths[index]
            score = weight * idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length / corpus.average_length))
            if score > best[index].get(asked, 0):
                best[index][asked] = score

    for word in words:
        add(word, 1.0, word)
        for other in _SYNONYMS.get(word, set()) - words:
            add(other, SYNONYM_WEIGHT, word)  # stands in for a missing word, and is not added to it
    return {index: (sum(found.values()), len(found) / len(words)) for index, found in best.items()}


def vector_scores(corpus, query, allowed, filters):
    """Cosine similarity, as {index: similarity}. Empty when embeddings are not available."""
    model = embeddings.model_id()
    if not embeddings.available() or not any(c.embedding_model == model for c in corpus.chunks):
        return {}
    if cache.get(PAUSE_KEY):
        return {}
    try:
        query_vector = embeddings.embed_query(query)
        if vectors.on_postgres():
            position = {chunk.pk: index for index, chunk in enumerate(corpus.chunks)}
            near = vectors.nearest(query_vector, model, **filters)
            return {position[pk]: similarity for pk, similarity in near.items() if position.get(pk) in allowed}
    except Exception as error:
        logger.warning("Vector search failed, using keywords only for a while: %s", str(error)[:200])
        cache.set(PAUSE_KEY, True, PAUSE_SECONDS)  # do not make every customer wait for a service that said no
        return {}
    return {
        i: sum(a * b for a, b in zip(query_vector, c.embedding)) for i, c in enumerate(corpus.chunks)
        if i in allowed and c.embedding and c.embedding_model == model
    }


def search(query, product_type="", source_types=None, limit=5, skip_types=(), sources=None, per_source=None, min_share=None):
    """Best matching chunks, or an empty list when nothing is relevant enough.

    sources: only these source ids. per_source: at most this many chunks from one document.
    Hybrid: keyword ranks (BM25 with synonyms) and vector ranks are fused (reciprocal rank fusion). On PostgreSQL both
    run in the database (full-text index and pgvector), so nothing is loaded into memory first.
    """
    filters = {"product_type": product_type, "source_types": source_types, "skip_types": skip_types, "sources": sources}
    if vectors.on_postgres() and settings.SEARCH_IN_DATABASE:
        # The embedding is a call to another service: it runs while the database does the keyword search.
        with ThreadPoolExecutor(max_workers=1) as pool:
            vector = pool.submit(_query_vector, query)
            keywords = vectors.keyword_matches(_word_groups(query), synonym_weight=SYNONYM_WEIGHT, **filters)
            similar = _postgres_vector_scores(vector, filters)
        chunk_of = _fetch
    else:
        corpus = _load()
        allowed = {
            i for i, c in enumerate(corpus.chunks)
            if (not product_type or c.product_type in ("", product_type))
            and (not source_types or c.source_type in source_types)
            and c.source_type not in skip_types
            and (sources is None or c.source_id in sources)
        }
        keywords = keyword_scores(corpus, query, allowed)
        similar = vector_scores(corpus, query, allowed, filters)
        chunk_of = lambda keys: {key: corpus.chunks[key] for key in keys}  # noqa: E731
    return _pick(keywords, similar, chunk_of, limit, per_source, min_share)


def _word_groups(query):
    """One list per asked word: the word, then its synonyms the customer did not also say."""
    words = sorted(set(tokenize(query)))
    return [[word, *sorted(_SYNONYMS.get(word, set()) - set(words))] for word in words]


def _fetch(ids):
    return KnowledgeChunk.objects.defer("embedding").in_bulk(list(ids))


def _query_vector(query):
    """The query's embedding, or None when embeddings are off or paused. Touches no database (runs on a thread)."""
    if not embeddings.available() or cache.get(PAUSE_KEY):
        return None
    try:
        return embeddings.embed_query(query)
    except Exception as error:
        logger.warning("Vector search failed, using keywords only for a while: %s", str(error)[:200])
        cache.set(PAUSE_KEY, True, PAUSE_SECONDS)  # do not make every customer wait for a service that said no
        return None


def _postgres_vector_scores(vector, filters):
    model = embeddings.model_id()
    vector = vector.result()
    if vector is None:
        return {}
    has_vectors = cache.get(f"vectors:exist:{model}")
    if has_vectors is None:
        has_vectors = vectors.exist(model)
        cache.set(f"vectors:exist:{model}", has_vectors, 600)
    if not has_vectors:
        return {}
    try:
        return vectors.nearest(vector, model, **filters)
    except Exception as error:
        logger.warning("Vector search failed, using keywords only: %s", str(error)[:200])
        return {}


def _pick(keywords, similar, chunk_of, limit, per_source, min_share):
    """Fuse the two rankings, keep what is relevant enough, at most per_source from one document."""
    fused = Counter()
    for rank, key in enumerate(sorted(keywords, key=lambda k: -keywords[k][0])):
        fused[key] += 1 / (RRF_K + rank + 1)
    for rank, key in enumerate(sorted(similar, key=lambda k: -similar[k])):
        fused[key] += 1 / (RRF_K + rank + 1)

    def relevant(key):
        if similar.get(key, 0) >= MIN_SIMILARITY:
            return True
        return keywords.get(key, (0, 0))[1] >= (min_share or MIN_KEYWORD_SHARE)

    ranked = [(key, score) for key, score in fused.most_common() if relevant(key)]
    chunks = chunk_of([key for key, _ in ranked[:max(limit * 8, 40)]])
    hits, used = [], Counter()
    for key, score in ranked:
        if len(hits) >= limit:
            break
        chunk = chunks.get(key)
        if chunk is None or (per_source and used[chunk.source_id] >= per_source):
            continue
        used[chunk.source_id] += 1
        hits.append(Hit(chunk, round(score, 5), similar.get(key)))
    return hits
