"""Where vectors live: pgvector on PostgreSQL, the JSON field elsewhere (development and tests)."""
import math

from django.db import connection, transaction
from django.db.models import Count, Max

from knowledge.models import KnowledgeChunk

CANDIDATES = 60   # nearest passages that take part in the ranking
EF_SEARCH = 200   # how widely HNSW looks, so that filters still leave enough


def on_postgres():
    return connection.vendor == "postgresql"


def literal(vector):
    """pgvector's text form, so no driver adapter is needed."""
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


def save(chunks, model):
    """chunks: [(KnowledgeChunk, vector)]"""
    if on_postgres():
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.executemany(
                "UPDATE chatbot_knowledgechunk SET vector = %s::vector, embedding = NULL, embedding_model = %s, updated_at = now() WHERE id = %s",
                [(literal(vector), model, chunk.pk) for chunk, vector in chunks])
        return
    for chunk, vector in chunks:
        chunk.embedding, chunk.embedding_model = vector, model
        chunk.save(update_fields=["embedding", "embedding_model", "updated_at"])


def forget(ids):
    """The text changed, so its vector no longer fits."""
    KnowledgeChunk.objects.filter(pk__in=ids).update(embedding=None, embedding_model="")
    if on_postgres() and ids:
        with connection.cursor() as cursor:
            cursor.execute("UPDATE chatbot_knowledgechunk SET vector = NULL WHERE id = ANY(%s)", [list(ids)])


def exist(model):
    return KnowledgeChunk.objects.filter(embedding_model=model).exists()


def filters_sql(product_type="", source_types=None, skip_types=(), sources=None):
    """([conditions], [values]) for the usual filters, shared by vector and keyword search."""
    where, values = [], []
    if product_type:
        where.append("product_type = ANY(%s)")
        values.append(["", product_type])
    if source_types:
        where.append("source_type = ANY(%s)")
        values.append(list(source_types))
    if skip_types:
        where.append("NOT source_type = ANY(%s)")
        values.append(list(skip_types))
    if sources is not None:
        where.append("source_id = ANY(%s)")
        values.append(list(sources))
    return where, values


def nearest_sql(vector, model, *, product_type="", source_types=None, skip_types=(), sources=None, limit=CANDIDATES):
    """(sql, parameters) for the nearest passages that pass the filters."""
    found, found_values = filters_sql(product_type, source_types, skip_types, sources)
    where, values = ["embedding_model = %s", "vector IS NOT NULL", *found], [model, *found_values]
    text = literal(vector)
    return (f"SELECT id, 1 - (vector <=> %s::vector) FROM chatbot_knowledgechunk WHERE {' AND '.join(where)} "
            "ORDER BY vector <=> %s::vector LIMIT %s", [text, *values, text, limit])


def nearest(vector, model, **filters):
    """{chunk id: cosine similarity} on PostgreSQL."""
    sql, values = nearest_sql(vector, model, **filters)
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(f"SET LOCAL hnsw.ef_search = {int(EF_SEARCH)}")
        cursor.execute(sql, values)
        return dict(cursor.fetchall())


KEYWORD_CANDIDATES = 200
_FREQUENCY = {}  # (word, corpus version) -> passages containing it; words are few, so this stays small


def _frequencies(words):
    """{word: number of passages that contain it}, and the passage count, cached until a passage changes."""
    stats = KnowledgeChunk.objects.aggregate(n=Count("pk"), latest=Max("updated_at"))
    version = (stats["n"], stats["latest"])
    missing = [w for w in words if (w, version) not in _FREQUENCY]
    if missing:
        if len(_FREQUENCY) > 20000:
            _FREQUENCY.clear()
        counts = ", ".join("count(*) FILTER (WHERE search @@ plainto_tsquery('english', %s))" for _ in missing)
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT {counts} FROM chatbot_knowledgechunk", missing)
            for word, count in zip(missing, cursor.fetchone()):
                _FREQUENCY[(word, version)] = count
    return {w: _FREQUENCY[(w, version)] for w in words}, stats["n"] or 1


def keyword_matches(groups, *, product_type="", source_types=None, skip_types=(), sources=None, synonym_weight=0.3):
    """{chunk id: (score, share of the asked words present)} from the full-text index.

    groups: one list per asked word, the word first and then its synonyms. Like BM25, a rare word counts far more
    than a common one (IDF), and a synonym stands in for a missing word at synonym_weight; ts_rank, normalised by
    length, plays the part of term frequency. Words are passed as parameters, so nothing typed becomes SQL."""
    frequency, total = _frequencies(sorted({w for words in groups for w in words}))
    idf = {w: math.log(1 + (total - n + 0.5) / (n + 0.5)) for w, n in frequency.items() if n}
    groups = [[w for w in words if w in idf] for words in groups]
    asked_count = len(groups)
    groups = [words for words in groups if words]
    if not groups:
        return {}
    scores, present, any_word, values, score_values, present_values = [], [], [], [], [], []
    for words in groups:
        terms = []
        for n, word in enumerate(words):
            weight = idf[word] * (1.0 if n == 0 else synonym_weight)
            terms.append("%s * ts_rank(search, plainto_tsquery('english', %s), 1)")
            score_values += [weight, word]
        scores.append(terms[0] if len(terms) == 1 else f"GREATEST({', '.join(terms)})")
        either = " || ".join(["plainto_tsquery('english', %s)"] * len(words))
        present.append(f"(CASE WHEN search @@ ({either}) THEN 1 ELSE 0 END)")
        present_values += words
        any_word.append(either)
        values += words
    found, found_values = filters_sql(product_type, source_types, skip_types, sources)
    where = " AND ".join([f"search @@ ({' || '.join(any_word)})", *found])
    sql = (f"SELECT id, {' + '.join(scores)}, ({' + '.join(present)})::float / %s "
           f"FROM chatbot_knowledgechunk WHERE {where} ORDER BY 2 DESC LIMIT %s")
    with connection.cursor() as cursor:
        cursor.execute(sql, [*score_values, *present_values, asked_count, *values, *found_values, KEYWORD_CANDIDATES])
        return {pk: (rank, share) for pk, rank, share in cursor.fetchall()}
