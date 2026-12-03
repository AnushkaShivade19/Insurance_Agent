"""Interface and chat text for the languages nobody has written by hand yet.

`manage.py translate_interface` makes one file per language with Bhashini. Hand-written text
always wins over these files, and a native speaker should check them before launch.
"""
import json
from functools import lru_cache

from django.conf import settings

LOCALES_DIR = settings.BASE_DIR / "data" / "locales"


@lru_cache(maxsize=None)
def load(code):
    path = LOCALES_DIR / f"{code}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def interface(code):
    """Interface text by key, for the website and the app."""
    return load(code).get("ui", {})


def chat(code):
    return load(code).get("chat", {})
