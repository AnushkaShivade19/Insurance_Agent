"""Write a plain summary of every real policy from its own text, then translate it with Bhashini.

    python manage.py summarize_policies                  # what is missing, in English and every language
    python manage.py summarize_policies --english-only
    python manage.py summarize_policies --policy lic-group-micro-term-assurance --force

Brand names are written in each language's script first (`manage.py name_policies`), so run that before this.
The language model may use only the passages it is given and must say "not stated" rather than guess.
Have a person check the summaries before launch: they describe real products of real insurers.
"""
import hashlib
import json
import re
import time

from django.core.management.base import BaseCommand
from pydantic import BaseModel, Field

from core import llm
from core.languages import LANGUAGES
from insurance import catalog
from knowledge.models import KnowledgeChunk
from knowledge.policies import SOURCE_TYPE
from speech import services as speech

KEYWORDS = re.compile(r"\b(cover|covered|benefit|exclusion|not covered|eligib|entry age|sum insured|sum assured|premium|waiting period)", re.I)
MAX_CHARS = 9000

PROMPT = """You write short, plain summaries of Indian insurance policies for people in villages who read little.
Use ONLY the passages below, from the policy's own documents. If something is not in them, leave it out.
Simple words, short sentences, no legal terms, no numbers you did not see. Never invent a premium or amount.

Policy: {name}, by {insurer}

PASSAGES
{text}"""


class Summary(BaseModel):
    summary: str = Field(description="Two short sentences: what this policy is and who it protects")
    covers: list[str] = Field(description="Up to 4 main things it pays for, each under 12 words")
    not_covered: list[str] = Field(description="Up to 3 main things it does not pay for, each under 12 words; empty if not in the passages")
    who: str = Field(description="One sentence on who can buy it (age, occupation), or empty if not in the passages")


def passages(policy):
    chunks = list(KnowledgeChunk.objects.filter(source_type=SOURCE_TYPE, source_id__in=[d["slug"] for d in policy["documents"]])
                  .order_by("source_id", "chunk_index").values_list("text", flat=True))
    chosen = chunks[:5] + [c for c in chunks[5:] if KEYWORDS.search(c)]
    text = ""
    for chunk in chosen:
        if len(text) + len(chunk) > MAX_CHARS:
            break
        text += chunk.strip() + "\n---\n"
    return text


# Words that describe rather than name: a policy called only these is translated like any other words.
GENERIC = {"insurance", "policy", "scheme", "plan", "of", "and", "india", "government", "livestock", "cattle", "weather",
           "agriculture", "pump", "set", "coconut", "palm", "health", "life", "crop", "home", "two", "wheeler"}


def brand_names(policy):
    """The policy's and insurer's names when they are brands ("Care Senior"), longest first."""
    names = {policy["name"], policy["insurer"]}
    return sorted((n for n in names if set(re.findall(r"[a-z]+", n.lower())) - GENERIC), key=len, reverse=True)


def protect(lines, policy, code):
    """Put the script-written names in before translating, so "Care Senior" is not translated to "worry, senior"."""
    names = [(re.compile(re.escape(n), re.IGNORECASE), catalog.local(n, code)) for n in brand_names(policy)]
    names = [(pattern, written) for pattern, written in names if written]
    out = []
    for line in lines:
        for pattern, written in names:
            line = pattern.sub(written, line)
        out.append(line)
    return out


def mentions_brand(body, policy):
    text = " ".join([body["summary"], body["who"], *body["covers"], *body["not_covered"]]).lower()
    return any(n.lower() in text for n in brand_names(policy))


def fingerprint(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


class Command(BaseCommand):
    help = "Summarize every real policy and translate the summaries."

    def add_arguments(self, parser):
        parser.add_argument("--policy", action="append", help="Only this policy id (repeatable)")
        parser.add_argument("--english-only", action="store_true")
        parser.add_argument("--force", action="store_true", help="Write the English summaries again")

    def handle(self, *args, policy=None, english_only=False, force=False, **options):
        catalog.SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
        english_path = catalog.SUMMARY_DIR / "en.json"
        english = json.loads(english_path.read_text(encoding="utf-8")) if english_path.exists() else {}
        wanted = [p for p in catalog.policies() if not policy or p["id"] in policy]
        writer = llm.router_llm().with_structured_output(Summary)

        for item in wanted:
            if item["id"] in english and not force:
                continue
            text = passages(item)
            if not text:
                self.stderr.write(f"{item['id']}: no text in the knowledge base, skipped")
                continue
            for attempt in (1, 2, 3):
                try:
                    found = writer.invoke(PROMPT.format(name=item["name"], insurer=item["insurer"], text=text))
                    break
                except Exception as error:  # a rate limit: wait and try again
                    self.stderr.write(f"{item['id']}: {error.__class__.__name__}, waiting")
                    time.sleep(20 * attempt)
            else:
                continue
            body = {"summary": found.summary.strip(), "covers": [c.strip() for c in found.covers if c.strip()][:4],
                    "not_covered": [c.strip() for c in found.not_covered if c.strip()][:3], "who": found.who.strip()}
            english[item["id"]] = {**body, "source": fingerprint(body)}
            english_path.write_text(json.dumps(english, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            self.stdout.write(f"{item['id']}: summarized")

        if english_only:
            catalog.clear()
            return
        for code in LANGUAGES:
            if code == "en":
                continue
            path = catalog.SUMMARY_DIR / f"{code}.json"
            done = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            by_id = {p["id"]: p for p in catalog.policies()}
            # Again when the English changed, or when brand names were translated as words before names were kept.
            todo = [pid for pid, body in english.items() if done.get(pid, {}).get("source") != body["source"]
                    or (pid in by_id and not done[pid].get("names_kept") and mentions_brand(body, by_id[pid]))]
            made = 0
            for pid in todo:
                body = english[pid]
                lines = [line or "." for line in [body["summary"], body["who"], *body["covers"], *body["not_covered"]]]
                if pid in by_id:
                    lines = protect(lines, by_id[pid], code)
                found = None
                for wait in (0, 10, 30, 60):  # Bhashini drops a call now and then, or asks us to slow down
                    time.sleep(wait)
                    found = speech.translate_many(lines, "en", code)
                    if found:
                        break
                if not found:
                    self.stderr.write(f"{code}: {pid} could not be translated; run the command again later")
                    continue
                covers, gone = len(body["covers"]), len(body["not_covered"])
                done[pid] = {"summary": found[0], "who": found[1] if body["who"] else "", "covers": found[2:2 + covers],
                             "not_covered": found[2 + covers:2 + covers + gone], "source": body["source"], "names_kept": True}
                made += 1
                path.write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")  # keep each one
            self.stdout.write(f"{code}: {made} of {len(todo)} translated")
        catalog.clear()
