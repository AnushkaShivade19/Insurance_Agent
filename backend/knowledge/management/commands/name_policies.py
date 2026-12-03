"""Write every policy's name and insurer (real policies and the site's own plans) in each language's own script, the way it sounds.

    python manage.py name_policies                   # only names not written yet
    python manage.py name_policies --language ta --force

Names of products and companies are transliterated, not translated: "Care Health" becomes "केअर हेल्थ", never
"स्वास्थ्य देखभाल". Each language gets data/policy_names/<code>.json, an {English: written} map that
`insurance.catalog.local` reads. Have a native speaker check them before launch.
"""
import json
import re
import time

from django.core.management.base import BaseCommand, CommandError
from pydantic import BaseModel, Field

from core import llm
from core.languages import LANGUAGES
from insurance import catalog
from insurance.models import InsuranceProduct

BATCH = 25

PROMPT = """Write each Indian insurance product or company name below in {language}, in the same script as "{native}".
Transliterate: keep how the name SOUNDS, so a {language} speaker reads it aloud the way an Indian says it in English.
Do not translate brand words. Spell acronyms letter by letter in the script (LIC, PMSBY). Keep digits, brackets and
punctuation. Hindi words that are already Indian (Bima, Jeevan, Suraksha, Fasal, Yojana) are written as they are said.
Return exactly {count} names, in the same order.

{names}"""


LATIN = re.compile(r"[A-Za-z]")


def clean(written):
    """A number like "1. " copied from the list is not part of the name."""
    written = written.strip()
    return written.split(". ", 1)[-1] if written[:1].isdigit() and ". " in written[:4] else written


class Names(BaseModel):
    names: list[str] = Field(description="The names written in the script, one for each input, same order")


class Command(BaseCommand):
    help = "Write policy and insurer names in every language's script."

    def add_arguments(self, parser):
        parser.add_argument("--language", action="append", help="Only this language (repeatable)")
        parser.add_argument("--force", action="store_true", help="Write every name again")

    def handle(self, *args, language=None, force=False, **options):
        wanted = language or [code for code in LANGUAGES if code != "en"]
        unknown = [code for code in wanted if code not in LANGUAGES or code == "en"]
        if unknown:
            raise CommandError(f"Unknown language: {', '.join(unknown)}")
        english = sorted({p["name"] for p in catalog.policies()} | {p["insurer"] for p in catalog.policies()}
                         | set(InsuranceProduct.objects.values_list("name", flat=True)))  # the site's own plans too
        writer = llm.router_llm().with_structured_output(Names)
        catalog.NAMES_DIR.mkdir(parents=True, exist_ok=True)

        for code in wanted:
            lang = LANGUAGES[code]
            path = catalog.NAMES_DIR / f"{code}.json"
            done = {} if force or not path.exists() else json.loads(path.read_text(encoding="utf-8"))
            todo = [name for name in english if name not in done]
            for start in range(0, len(todo), BATCH):
                batch = todo[start:start + BATCH]
                for attempt in (1, 2, 3):
                    if not batch:
                        break
                    prompt = PROMPT.format(language=lang.name, native=lang.native, count=len(batch),
                                           names="\n".join(f"{i + 1}. {name}" for i, name in enumerate(batch)))
                    try:
                        found = [clean(n) for n in writer.invoke(prompt).names]
                    except Exception as error:  # a rate limit: wait and try again
                        self.stderr.write(f"{code}: {error.__class__.__name__}, waiting")
                        time.sleep(15 * attempt)
                        continue
                    if len(found) != len(batch):
                        self.stderr.write(f"{code}: got {len(found)} names for {len(batch)}, asking again")
                        continue
                    # Keep the ones fully in the script; ask again for any with English letters left in them.
                    done.update({name: written for name, written in zip(batch, found) if written and not LATIN.search(written)})
                    batch = [name for name in batch if name not in done]
                    path.write_text(json.dumps(dict(sorted(done.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                if batch:
                    self.stderr.write(f"{code}: {len(batch)} names left in English; run the command again later")
            self.stdout.write(f"{code}: {sum(name in done for name in english)} of {len(english)} names")
        catalog.clear()
