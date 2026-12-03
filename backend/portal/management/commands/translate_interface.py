"""Machine-translate the interface and the fixed chat sentences into every language with Bhashini.

    python manage.py translate_interface               # only what is new or changed
    python manage.py translate_interface --language sat --force

English comes from frontend/src/shared/locales/en.json and chatbot/agent/strings.py. Each language gets
backend/data/locales/<code>.json, which the server sends to the website and the app. Hindi and
Marathi are written by hand, so they are left alone.
"""
import json
import re

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from chatbot.agent import strings
from core import locales
from core.languages import LANGUAGES
from speech import services as speech

HAND_WRITTEN = {"en", "hi", "mr"}
LABELS = ("ui.sakhiName", "ui.type_", "ui.status_")  # one or two words: a full stop added by the translator is wrong
END_MARK = re.compile(r"[\s।॥᱾۔.]+$")


def tidy(key, text):
    return END_MARK.sub("", text) if key.startswith(LABELS) else text
ENGLISH_UI = settings.BASE_DIR.parent / "frontend" / "src" / "shared" / "locales" / "en.json"


def chat_english():
    """The chat sentences as flat "path": text pairs."""
    flat = {name: getattr(strings, name)["en"] for name in ("GREETING", "OUT_OF_SCOPE", "BUSY", "GUARDED", "PII_NOTE")}
    flat.update({f"SUGGESTIONS.{i}": text for i, text in enumerate(strings.SUGGESTIONS["en"])})
    for intent, texts in strings.FOLLOW_UPS["en"].items():
        flat.update({f"FOLLOW_UPS.{intent}.{i}": text for i, text in enumerate(texts)})
    return flat


def unflatten(flat):
    chat = {}
    for path, text in flat.items():
        name, *rest = path.split(".")
        if not rest:
            chat[name] = text
        elif name == "SUGGESTIONS":
            chat.setdefault(name, []).append((int(rest[0]), text))
        else:
            chat.setdefault(name, {}).setdefault(rest[0], []).append((int(rest[1]), text))
    ordered = lambda pairs: [text for _, text in sorted(pairs)]
    if "SUGGESTIONS" in chat:
        chat["SUGGESTIONS"] = ordered(chat["SUGGESTIONS"])
    if "FOLLOW_UPS" in chat:
        chat["FOLLOW_UPS"] = {intent: ordered(pairs) for intent, pairs in chat["FOLLOW_UPS"].items()}
    return chat


class Command(BaseCommand):
    help = "Machine-translate the interface into every language Bhashini offers."

    def add_arguments(self, parser):
        parser.add_argument("--language", action="append", help="Only this language (repeatable)")
        parser.add_argument("--force", action="store_true", help="Translate everything again")

    def handle(self, *args, language=None, force=False, **options):
        if not ENGLISH_UI.exists():
            raise CommandError(f"{ENGLISH_UI} not found. Run this from a full checkout.")
        english = {f"ui.{key}": text for key, text in json.loads(ENGLISH_UI.read_text(encoding="utf-8")).items()}
        english.update({f"chat.{path}": text for path, text in chat_english().items()})
        wanted = language or [code for code in LANGUAGES if code not in HAND_WRITTEN]
        unknown = [code for code in wanted if code not in LANGUAGES]
        if unknown:
            raise CommandError(f"Unknown language: {', '.join(unknown)}")
        locales.LOCALES_DIR.mkdir(parents=True, exist_ok=True)

        for code in wanted:
            path = locales.LOCALES_DIR / f"{code}.json"
            old = json.loads(path.read_text(encoding="utf-8")) if path.exists() and not force else {}
            known = old.get("source", {})
            done = {f"ui.{k}": v for k, v in old.get("ui", {}).items()}
            done.update({f"chat.{k}": v for k, v in old.get("flat_chat", {}).items()})
            todo = [key for key, text in english.items() if force or known.get(key) != text or key not in done]
            if todo:
                found = speech.translate_many([english[key] for key in todo], "en", code)
                if found is None:
                    self.stderr.write(f"{code}: translation failed, kept what was there")
                    continue
                done.update((key, tidy(key, text)) for key, text in zip(todo, found))
            done = {key: text for key, text in done.items() if key in english}  # drop removed keys
            flat_chat = {key[5:]: text for key, text in done.items() if key.startswith("chat.")}
            path.write_text(json.dumps({
                "language": code,
                "note": "Machine translated by Bhashini. Have a native speaker check it.",
                "ui": {key[3:]: text for key, text in done.items() if key.startswith("ui.")},
                "chat": unflatten(flat_chat),
                "flat_chat": flat_chat,
                "source": english,
            }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            self.stdout.write(f"{code}: {len(todo)} translated, {len(done)} in all")
        locales.load.cache_clear()
