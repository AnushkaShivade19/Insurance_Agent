"""The two searches, used by the retrieve step and by the agent's own tools.

Each returns plain rows and notes on the context what it found, so the page can show sources and document cards.
"""
import re
from collections import Counter

from insurance.models import PolicyDocument
from knowledge import policies, retriever

GENERIC = set("rule guideline wording brochure document term condition life health cattle livestock accident group plan scheme bima yojana micro only year motor package cover general national new india government".split())


def site(ctx, query, product_type="", limit=5, min_share=None):
    """This site's plans, FAQs, articles and claim guides."""
    hits = retriever.search(query, product_type or "", skip_types=(policies.SOURCE_TYPE,), limit=limit, min_share=min_share)
    for hit in hits[:3]:
        source = {"title": hit.chunk.title, "url": hit.chunk.url}
        if source not in ctx.sources:
            ctx.sources.append(source)
    return [{"title": h.chunk.title, "kind": h.chunk.source_type, "text": h.chunk.text} for h in hits]


def publishers(product_type=""):
    documents = PolicyDocument.objects.filter(product_type__in=["", product_type]) if product_type else PolicyDocument.objects.all()
    return sorted(set(documents.values_list("insurer", flat=True)))


def named_documents(query, chosen):
    """Documents whose own name is in the question, such as PMSBY or Optima Secure: their other passages are then in reach too."""
    words = set(retriever.tokenize(query))
    titles = {d.slug: set(retriever.tokenize(d.title)) - GENERIC for d in chosen}
    shared = Counter(word for title in titles.values() for word in title)
    rare = {slug: {w for w in title & words if shared[w] <= 4} for slug, title in titles.items()}
    best = max((len(found) for found in rare.values()), default=0)
    acronyms = {w.lower() for d in chosen for w in re.findall(r"\b[A-Z]{4,}\b", d.title)}
    named = {slug for slug, found in rare.items() if found & acronyms or (best >= 2 and len(found) == best)}
    return [d for d in chosen if d.slug in named] if 0 < len(named) <= 4 else list(chosen)


def documents(ctx, query, product_type="", insurer="", limit=5):
    """Passages from real policy documents. None when the named insurer has no document here."""
    chosen = PolicyDocument.objects.all()
    if product_type:
        chosen = chosen.filter(product_type__in=["", product_type])
    if insurer:
        chosen = chosen.filter(insurer__icontains=insurer)
        if not chosen.exists():
            return None
    found = {d.slug: d for d in named_documents(query, chosen)}
    hits = retriever.search(query, source_types=(policies.SOURCE_TYPE,), sources=found, limit=limit,
                            per_source=2 if len(found) > 3 else None)
    rows = {}
    for hit in hits:
        document = found[hit.chunk.source_id]
        rows.setdefault(document.slug, {
            "title": document.title, "insurer": document.insurer, "product_type": document.product_type,
            "type_label": document.get_product_type_display(),
            "kind": document.kind, "uin": document.uin, "page": hit.chunk.page, "url": hit.chunk.url})
    if rows:
        earlier = next((c["data"] for c in ctx.cards if c["type"] == "policy_documents"), [])
        ctx.add_card("policy_documents", list({r["url"].split("#")[0]: r for r in [*earlier, *rows.values()]}.values())[:6])
    return [{
        "insurer": found[h.chunk.source_id].insurer, "document": found[h.chunk.source_id].title,
        "product_type": found[h.chunk.source_id].product_type, "page": h.chunk.page, "text": h.chunk.text} for h in hits]
