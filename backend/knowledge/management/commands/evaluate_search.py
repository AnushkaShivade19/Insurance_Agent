import json
import re
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from knowledge import policies, retriever


class Command(BaseCommand):
    help = "Ask the questions in data/search_questions.json and report how often a returned passage holds the answer."

    def handle(self, *args, **options):
        questions = json.loads((settings.BASE_DIR / "data" / "search_questions.json").read_text(encoding="utf-8"))
        retriever.search("warm up")
        first = top = 0
        reciprocal = 0.0
        started = time.perf_counter()
        for question in questions:
            hits = retriever.search(question["ask"], question["type"], source_types=(policies.SOURCE_TYPE,), limit=5, per_source=2)
            ranks = [n for n, hit in enumerate(hits, 1) if re.search(question["answer"], hit.chunk.text, re.IGNORECASE | re.DOTALL)]
            if not ranks:
                self.stdout.write(self.style.WARNING(f"MISS  {question['ask']}  -> {[hit.chunk.title[:40] for hit in hits[:2]]}"))
                continue
            top += 1
            first += ranks[0] == 1
            reciprocal += 1 / ranks[0]
        total = len(questions)
        speed = (time.perf_counter() - started) / total * 1000
        self.stdout.write(self.style.SUCCESS(
            f"{total} questions. Answer in the first passage: {first / total:.0%}. In the first five: {top / total:.0%}. "
            f"MRR {reciprocal / total:.2f}. {speed:.0f} ms per search."))
