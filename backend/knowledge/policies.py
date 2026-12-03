"""Policy PDFs: download, read page by page, and turn into chunks that remember their page."""
import bisect
import hashlib
import io
import json
import logging
import re
from collections import Counter

import requests
from django.conf import settings
from django.db import transaction

from insurance.models import InsuranceProduct, PolicyDocument
from knowledge.models import KnowledgeChunk

logger = logging.getLogger(__name__)

SOURCE_TYPE = "policy"
CHUNK_CHARS = 1100
OVERLAP_CHARS = 150
MAX_PDF_BYTES = 30 * 1024 * 1024
MANIFEST = settings.BASE_DIR / "data" / "policy_documents.json"
STORED = ("title", "insurer", "product_type", "kind", "uin", "source_url", "sha256")
FOLDER = settings.BASE_DIR / "data" / "policies"


class PolicyFileError(Exception):
    """The file is missing, too large, not a PDF, or not the one that was checked."""


def manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- files
def fetch(entry):
    """The PDF's bytes, from disk or from its address. The checksum must match the manifest."""
    path = FOLDER / f"{entry['slug']}.pdf"
    if path.exists():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == entry["sha256"]:
            return data
    response = requests.get(entry["download_url"], timeout=90, stream=True,
                            headers={"User-Agent": "Mozilla/5.0 (compatible; policy-reader)"})
    response.raise_for_status()
    data = b""
    for part in response.iter_content(256 * 1024):
        data += part
        if len(data) > MAX_PDF_BYTES:
            raise PolicyFileError("The file is too large.")
    if not data.startswith(b"%PDF"):
        raise PolicyFileError("The address did not return a PDF.")
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise PolicyFileError("The document has changed since it was checked. Review it and update the manifest.")
    FOLDER.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def read_pages(data):
    from pypdf import PdfReader
    return [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]


# ---------------------------------------------------------------- text
def _line_key(line):
    return re.sub(r"\d+", "#", line.strip().lower())


def clean_pages(pages):
    """Drop headers, footers and page numbers: lines that repeat on many pages."""
    seen = Counter(key for page in pages for key in {_line_key(line) for line in page.splitlines()} if key)
    limit = max(3, len(pages) * 0.4)
    cleaned = []
    for page in pages:
        lines = [line.strip() for line in page.replace("\x00", "").splitlines()]
        lines = [line for line in lines if line and seen[_line_key(line)] < limit]
        text = "\n".join(lines)
        text = re.sub(r"(\w)-\n(?=[a-z])", r"\1", text)  # a word split at the end of a line
        text = re.sub(r"(?<![.:;?!\n])\n(?=[a-z(,])", " ", text)  # a sentence that runs on
        cleaned.append(re.sub(r"[ \t]+", " ", text).strip())
    return cleaned


def _splitter():
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_CHARS, chunk_overlap=OVERLAP_CHARS, add_start_index=True, keep_separator="end",
        separators=["\n\n", ". ", "। ", "\n", " ", ""])


def chunk_pages(pages):
    """[(page number, text)]. Text may run over a page end, so a clause is not cut there."""
    starts, text = [], ""
    for page in pages:
        starts.append(len(text))
        text += page + "\n\n"
    return [
        (bisect.bisect_right(starts, piece.metadata["start_index"]), piece.page_content)
        for piece in _splitter().create_documents([text])
        if len(re.findall(r"[A-Za-z]{3,}", piece.page_content)) >= 12  # skip tables of numbers and empty forms
    ]


# ---------------------------------------------------------------- database
@transaction.atomic
def save(entry, data):
    """Store the document and its chunks. Returns the number of chunks."""
    pages = clean_pages(read_pages(data))
    document, _ = PolicyDocument.objects.update_or_create(slug=entry["slug"], defaults={
        key: entry[key] for key in STORED
    } | {"pages": len(pages)})
    KnowledgeChunk.objects.filter(source_type=SOURCE_TYPE, source_id=document.slug).delete()
    chunks = [
        KnowledgeChunk(
            source_type=SOURCE_TYPE, source_id=document.slug, chunk_index=index, title=f"{document.insurer}: {document.title}"[:250],
            text=text, page=page, product_type=document.product_type, url=f"{document.source_url}#page={page}",
            content_hash=hashlib.sha256(text.encode()).hexdigest())
        for index, (page, text) in enumerate(chunk_pages(pages))
    ]
    KnowledgeChunk.objects.bulk_create(chunks, batch_size=500)
    return len(chunks)


def is_current(entry):
    """Already stored, from this exact file and entry."""
    stored = {key: entry[key] for key in STORED}
    return (PolicyDocument.objects.filter(slug=entry["slug"], **stored).exists()
            and KnowledgeChunk.objects.filter(source_type=SOURCE_TYPE, source_id=entry["slug"]).exists())


def remove_missing(slugs):
    """Forget documents that left the manifest."""
    old = PolicyDocument.objects.exclude(slug__in=slugs)
    KnowledgeChunk.objects.filter(source_type=SOURCE_TYPE).exclude(source_id__in=slugs).delete()
    count = old.count()
    old.delete()
    return count


def link_plans():
    """Connect this site's plans to the wording their claims are checked against. A link set in the admin is kept."""
    linked = 0
    for row in json.loads((settings.BASE_DIR / "data" / "plan_wordings.json").read_text(encoding="utf-8")):
        wording = PolicyDocument.objects.filter(slug=row["wording"]).first()
        product = InsuranceProduct.objects.filter(name=row["product"]).first()
        if wording and product:
            linked += 1
            if product.wording_id is None:
                InsuranceProduct.objects.filter(pk=product.pk).update(wording=wording, claim_terms=row["terms"])
    return linked
