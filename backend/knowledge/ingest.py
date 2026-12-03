"""Turns products, FAQs, articles, claim guides and brochures into searchable chunks."""
import hashlib
import logging
import re
import time
from dataclasses import dataclass

from claims.models import ClaimStep, DocumentRequirement
from core import spa
from insurance.models import FAQ, Article, InsuranceProduct
from knowledge.models import KnowledgeChunk

from . import embeddings, vectors

logger = logging.getLogger(__name__)

CHUNK_CHARS = 900
OVERLAP_CHARS = 150
EMBED_BATCH = 50
PACE_SECONDS = 31  # 50 texts every 31 seconds stays under 100 a minute


@dataclass
class Source:
    source_type: str
    source_id: str
    title: str
    text: str
    product_type: str = ""
    url: str = ""
    keep_whole: bool = False


def split_text(text, size=CHUNK_CHARS, overlap=OVERLAP_CHARS):
    """Split on paragraph, then sentence, then word boundaries, with a small overlap."""
    text = re.sub(r"[ \t]+", " ", re.sub(r"\r\n?", "\n", text)).strip()
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("। "))
            if cut < size // 2:
                cut = window.rfind(" ")
            if cut > size // 2:
                end = start + cut + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


# ---------------------------------------------------------------- sources
def product_source(product):
    """One chunk per product, so a premium never separates from its plan."""
    coverage = f"Cover (sum assured): ₹{product.coverage_amount:,.0f}. " if product.coverage_amount else ""
    features = "; ".join(f.strip() for f in product.key_features.splitlines() if f.strip())
    return Source(
        "product", str(product.pk), product.name,
        f"{product.name} is a {product.get_product_type_display()} plan. {product.description} "
        f"Key features: {features}. Premium: ₹{product.base_premium:,.0f} per year. {coverage}"
        f"Entry age: {product.min_entry_age} to {product.max_entry_age} years.",
        product.product_type, spa.product(product.pk), keep_whole=True,
    )


def brochure_source(product):
    if not product.brochure:
        return None
    try:
        from pypdf import PdfReader
        with product.brochure.open("rb") as handle:
            text = "\n\n".join(page.extract_text() or "" for page in PdfReader(handle).pages)
    except Exception as error:
        logger.warning("Brochure for product %s could not be read: %s", product.pk, error)
        return None
    if not text.strip():
        return None
    return Source("brochure", str(product.pk), f"{product.name} brochure", text,
                  product.product_type, spa.product(product.pk))


def faq_source(faq):
    return Source("faq", str(faq.pk), faq.question, f"Question: {faq.question}\nAnswer: {faq.answer}",
                  url=spa.LEARN, keep_whole=True)


def article_source(article):
    return Source("article", str(article.pk), article.title, article.content, url=spa.LEARN)


def claim_guide_source(product_type):
    steps = list(ClaimStep.objects.filter(product_type=product_type).order_by("step_number"))
    documents = list(DocumentRequirement.objects.filter(product_type=product_type))
    if not steps and not documents:
        return None
    label = dict(InsuranceProduct.POLICY_TYPE_CHOICES).get(product_type, product_type)
    lines = [f"How to make a {label} claim."]
    lines += [f"Step {s.step_number}: {s.description}" for s in steps]
    for name, wanted in (("Required documents", True), ("Optional documents", False)):
        items = [f"{d.name} ({d.help_text})" for d in documents if d.is_mandatory is wanted]
        if items:
            lines.append(f"{name}: " + "; ".join(items) + ".")
    return Source("claim_guide", product_type, f"{label} claim process", "\n".join(lines),
                  product_type, spa.NEW_CLAIM, keep_whole=True)


def all_sources():
    for product in InsuranceProduct.objects.filter(is_active=True):
        yield product_source(product)
        yield brochure_source(product)
    for faq in FAQ.objects.filter(is_active=True):
        yield faq_source(faq)
    for article in Article.objects.filter(is_active=True):
        yield article_source(article)
    for product_type, _ in InsuranceProduct.POLICY_TYPE_CHOICES:
        yield claim_guide_source(product_type)


# ---------------------------------------------------------------- writing
def sync_source(source):
    """Write one source's chunks. Unchanged chunks keep their embedding."""
    pieces = [source.text] if source.keep_whole else split_text(source.text)
    for index, piece in enumerate(pieces):
        digest = hashlib.sha256(f"{source.title}|{piece}".encode()).hexdigest()
        chunk, created = KnowledgeChunk.objects.get_or_create(
            source_type=source.source_type, source_id=source.source_id, chunk_index=index,
            defaults={"title": source.title[:250], "text": piece, "product_type": source.product_type,
                      "url": source.url, "content_hash": digest},
        )
        if not created and (chunk.content_hash != digest or chunk.url != source.url
                            or chunk.product_type != source.product_type):
            if chunk.content_hash != digest:
                vectors.forget([chunk.pk])
                chunk.embedding, chunk.embedding_model = None, ""
            chunk.title, chunk.text, chunk.content_hash = source.title[:250], piece, digest
            chunk.url, chunk.product_type = source.url, source.product_type
            chunk.save()
    KnowledgeChunk.objects.filter(
        source_type=source.source_type, source_id=source.source_id, chunk_index__gte=len(pieces)).delete()


def remove_source(source_type, source_id):
    KnowledgeChunk.objects.filter(source_type=source_type, source_id=str(source_id)).delete()


def sync_all():
    seen = set()
    for source in all_sources():
        if source:
            sync_source(source)
            seen.add((source.source_type, source.source_id))
    ours = KnowledgeChunk.objects.exclude(source_type="policy")  # those belong to load_policies
    for source_type, source_id in set(ours.values_list("source_type", "source_id")) - seen:
        remove_source(source_type, source_id)
    return KnowledgeChunk.objects.count()


def _wait_for(error):
    """Seconds to wait when only a per-minute limit was hit, or None when it is not worth waiting."""
    text = str(error)
    if "RateLimit" not in type(error).__name__ and "429" not in text:
        return None
    if re.search(r"per ?day|PerDay|daily", text, re.IGNORECASE):
        return None
    found = re.search(r"retry in ([0-9.]+)s", text)
    return min(float(found.group(1)) + 1, 90) if found else 60


def embed_missing(limit=None, report=None, patient=False):
    """Embed chunks that have no vector from the current model. Returns (done, left). Safe to run again."""
    pending = KnowledgeChunk.objects.exclude(embedding_model=embeddings.model_id()).order_by("pk")
    done = 0
    if embeddings.available():
        chunks = list((pending[:limit] if limit else pending).defer("embedding"))
        for start in range(0, len(chunks), EMBED_BATCH):
            batch = chunks[start:start + EMBED_BATCH]
            made = None
            for attempt in range(6 if patient else 1):
                try:
                    made = embeddings.embed_documents([(chunk.title, chunk.text) for chunk in batch])
                    break
                except Exception as error:
                    wait = _wait_for(error) if patient else None
                    if wait is None or attempt == 5:
                        logger.warning("Embedding stopped: %s", str(error)[:300])
                        break
                    time.sleep(wait)  # a per-minute limit: go on where it stopped
            if made is None:
                break
            vectors.save(list(zip(batch, made)), embeddings.model_id())
            done += len(batch)
            if report:
                report(done, len(chunks))
            if patient and start + EMBED_BATCH < len(chunks):
                time.sleep(PACE_SECONDS)  # keeps under a free plan's per-minute limit
    return done, pending.count()
