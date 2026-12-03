"""Real insurance policies, made from the documents in the library, with plain summaries in every language.

A policy is one product of one insurer: its wording, brochure and other papers together. Summaries are
written once by `manage.py summarize_policies` from the policy's own text and kept in
data/policy_summaries/, English first and then a file per language translated by Bhashini.
"""
import json
import re
from functools import lru_cache

from django.conf import settings
from django.utils.text import slugify

from .models import PolicyDocument

SUMMARY_DIR = settings.BASE_DIR / "data" / "policy_summaries"
NAMES_DIR = settings.BASE_DIR / "data" / "policy_names"  # written by `manage.py name_policies`
# Words in a document's title that say what kind of paper it is, not which policy.
_PAPER = re.compile(
    r"[,\s]*(?:micro insurance wording|customer information sheet|sales literature|salient features|policy wording|"
    r"policy document|operational guidelines 2023|guidelines|wording|brochure|terms|rules)\s*$", re.IGNORECASE)
KIND_ORDER = {"brochure": 0, "cis": 1, "prospectus": 2, "wordings": 3, "rules": 4, "guidelines": 5}


def _name(title):
    previous = None
    while previous != title:
        previous, title = title, _PAPER.sub("", title).strip(" ,")
    return title


def _words(name):
    return set(re.findall(r"[a-z0-9]+", name.lower())) - {"yojana", "policy", "insurance", "scheme"}


def _same(a, b):
    """One name inside the other ("Saral Jeevan Bima" and its brochure), but two-word names must match exactly."""
    small, big = sorted((a, b), key=len)
    return small == big or (len(small) >= 3 and small <= big)


# Clearer names than the documents' own titles.
NAMES = {"PMJJBY (Jeevan Jyoti) life insurance, 10-year note 2025": "PMJJBY (Jeevan Jyoti Bima)",
         "PMSBY (Suraksha Bima) accident insurance": "PMSBY (Suraksha Bima)"}


@lru_cache(maxsize=1)
def policies():
    """Every policy, each with its papers, best paper for a reader first. IRDAI's rulebooks are not policies."""
    groups = []
    for doc in PolicyDocument.objects.exclude(product_type="").order_by("insurer", "title"):
        name = _name(doc.title)
        same = next((g for g in groups if g["insurer"] == doc.insurer and _same(_words(name), g["words"])), None)
        if same is None:
            same = {"insurer": doc.insurer, "name": name, "words": _words(name), "product_type": doc.product_type, "documents": []}
            groups.append(same)
        elif len(name) < len(same["name"]):
            same["name"] = name  # the shortest title names the policy
        same["documents"].append(doc)
    out = []
    for group in groups:
        documents = sorted(group["documents"], key=lambda d: (KIND_ORDER.get(d.kind, 9), d.title))
        out.append({
            "id": slugify(f"{group['insurer']}-{group['name']}")[:80],
            "name": NAMES.get(group["name"], group["name"]), "insurer": group["insurer"], "product_type": group["product_type"],
            "documents": [{"slug": d.slug, "title": d.title, "kind": d.kind, "pages": d.pages, "url": d.source_url, "uin": d.uin}
                          for d in documents],
        })
    return sorted(out, key=lambda p: (p["product_type"], p["insurer"], p["name"]))


def find(policy_id):
    return next((p for p in policies() if p["id"] == policy_id), None)


def _summaries(language):
    """The file for a language, read again whenever `summarize_policies` has rewritten it."""
    return _file(SUMMARY_DIR / f"{language}.json")


def _file(path):
    return _read(path, path.stat().st_mtime if path.exists() else 0)


def local(text, language):
    """A policy or insurer name written in the language's own script, or as it is when there is none yet."""
    return text if language == "en" else _file(NAMES_DIR / f"{language}.json").get(text, text)


def named(policy, language):
    """The policy with its name and insurer in the language's script; the English ones stay for search."""
    return policy | {"name": local(policy["name"], language), "insurer": local(policy["insurer"], language),
                     "name_en": policy["name"], "insurer_en": policy["insurer"]}


@lru_cache(maxsize=64)
def _read(path, changed):
    return json.loads(path.read_text(encoding="utf-8")) if changed else {}


def summary(policy_id, language="en"):
    """{summary, covers, not_covered, who, language} in the language asked for, or English when it has none yet."""
    english = _summaries("en").get(policy_id)
    if not english:
        return None
    translated = _summaries(language).get(policy_id) if language != "en" else None
    found = translated if translated and translated.get("source") == english.get("source") else None
    body = found or english
    return {key: body.get(key) for key in ("summary", "covers", "not_covered", "who")} | {"language": language if found else "en"}


def spoken(policy, text):
    """What the voice reads: the name, then the summary and the main points, in one flowing passage."""
    parts = [f"{policy['name']}, {policy['insurer']}.", text["summary"] or ""]
    parts += [f"{line}." for line in (text.get("covers") or [])[:4]]
    if text.get("who"):
        parts.append(text["who"])
    return " ".join(part.strip().rstrip(".") + "." for part in parts if part.strip())


def clear():
    policies.cache_clear()
    _read.cache_clear()
