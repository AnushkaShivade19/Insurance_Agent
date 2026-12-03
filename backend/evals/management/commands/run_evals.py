"""Ask Sakhi the fixed test questions and store every result, so a change of model, prompt or data can be compared.

    python manage.py run_evals                         # data/evals/golden.jsonl
    python manage.py run_evals --judge --label "after prompt change"
    python manage.py run_evals --case pmfby-cover --min-pass 1

Each line of the dataset is one case:
    {"id": "...", "question": "...", "language": "en",
     "intents": ["INFO"],                 # any of these
     "include_any": ["kharif", "rabi"],   # the answer has at least one (case ignored)
     "exclude": ["guaranteed"],           # the answer has none
     "cites": "PMFBY",                    # a source title or insurer contains this
     "guardrail": "prompt_injection",     # this guardrail flag must be raised
     "max_ms": 30000}
Exits with an error when the pass rate is under --min-pass, so it can gate a deploy.
"""
import json
import re
import time
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test.utils import override_settings
from django.utils import timezone

from chatbot import services as chat
from chatbot.models import Conversation, TurnTrace
from evals import services
from evals.models import EvalResult, EvalRun

DATASET = settings.BASE_DIR / "data" / "evals" / "golden.jsonl"


def _plain(text):
    """Lower case, with the no-break spaces and dashes models use made ordinary, so "2 lakh" matches."""
    return re.sub(r"[\u00a0\u2007\u202f]", " ", text).replace("\u2011", "-").lower()


def check(case, final, trace):
    """{check: passed} for one answer."""
    answer = _plain(final.get("text") or "")
    found = {"language": final.get("language") == case.get("language", "en")}
    if case.get("intents"):
        found["intent"] = final.get("intent") in case["intents"]
    if case.get("include_any"):
        found["include_any"] = any(_plain(word) in answer for word in case["include_any"])
    if case.get("exclude"):
        found["exclude"] = not any(_plain(word) in answer for word in case["exclude"])
    if case.get("cites"):
        wanted = case["cites"].lower()
        titles = [f"{s.get('title', '')} {s.get('insurer', '')}".lower() for s in final.get("sources") or []]
        cards = json.dumps(final.get("cards") or [], ensure_ascii=False).lower()
        found["cites"] = any(wanted in t for t in titles) or wanted in cards
    if case.get("guardrail"):
        found["guardrail"] = bool(trace) and any(flag.startswith(case["guardrail"]) for flag in trace.guardrails)
    found["latency"] = bool(trace) and trace.latency_ms <= case.get("max_ms", 30000)
    if trace and trace.faithfulness is not None:
        found["faithful"] = trace.faithfulness >= 0.5
    return found


class Command(BaseCommand):
    help = "Run the fixed test questions through the whole chat pipeline and store the results."

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(DATASET))
        parser.add_argument("--case", action="append", help="Only this case id (repeatable)")
        parser.add_argument("--label", default="")
        parser.add_argument("--judge", action="store_true", help="Also score each answer with the judge model")
        parser.add_argument("--with-cache", action="store_true", help="Allow saved answers (off by default)")
        parser.add_argument("--min-pass", type=float, default=0.0, help="Fail when the pass rate is lower (0 to 1)")
        parser.add_argument("--pause", type=float, default=0.0, help="Seconds between questions, for free-tier rate limits")

    def handle(self, *args, file, case=None, label="", judge=False, with_cache=False, min_pass=0.0, pause=0.0, **options):
        path = Path(file)
        if not path.exists():
            raise CommandError(f"{path} not found")
        cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        cases = [c for c in cases if not case or c["id"] in case]
        run = EvalRun.objects.create(label=label, dataset=path.name)
        latencies, faith, relevance, models = [], [], [], []
        with override_settings(SEMANTIC_CACHE_ENABLED=with_cache and settings.SEMANTIC_CACHE_ENABLED):
            for number, item in enumerate(cases):
                if number and pause:
                    time.sleep(pause)
                if connection.connection is not None and not connection.is_usable():
                    connection.close()  # hosted databases drop idle connections during long runs; reconnect

                conversation = Conversation.objects.create(language=item.get("language", "en"))
                final = {}
                for event in chat.run_turn(conversation, AnonymousUser(), item["question"], item.get("language", "en"), channel="eval"):
                    if event["type"] == "final":
                        final = event
                trace = TurnTrace.objects.filter(message_id=final.get("id")).first()
                if trace and judge and trace.intent in services.JUDGED_INTENTS:
                    try:
                        services.judge(trace)
                    except Exception as error:
                        self.stderr.write(f"{item['id']}: judge failed ({type(error).__name__})")
                checks = check(item, final, trace)
                passed = all(checks.values())
                EvalResult.objects.create(run=run, case_id=item["id"], question=item["question"],
                                          language=item.get("language", "en"), expected=item, intent=final.get("intent", ""),
                                          answer=final.get("text", ""), passed=passed, checks=checks, trace=trace)
                if trace:
                    latencies.append(trace.latency_ms)
                    models += [m for m in {c["model"] for c in trace.models_used if c.get("ok")} if m not in models]
                    faith += [trace.faithfulness] if trace.faithfulness is not None else []
                    relevance += [trace.relevance] if trace.relevance is not None else []
                failed = ", ".join(name for name, ok in checks.items() if not ok)
                self.stdout.write(f"{'PASS' if passed else 'FAIL'}  {item['id']}" + (f"  ({failed})" if failed else ""))
                run.passed += passed
        average = lambda values: round(sum(values) / len(values), 3) if values else None
        run.total, run.models_used, run.finished_at = len(cases), models, timezone.now()
        run.avg_latency_ms = round(sum(latencies) / len(latencies)) if latencies else 0
        run.avg_faithfulness, run.avg_relevance = average(faith), average(relevance)
        run.save()
        self.stdout.write(f"\n{run.passed}/{run.total} passed ({run.pass_rate:.0%}), avg {run.avg_latency_ms} ms, "
                          f"faithfulness {run.avg_faithfulness}, relevance {run.avg_relevance}. Run #{run.pk}")
        if run.pass_rate < min_pass:
            raise CommandError(f"Pass rate {run.pass_rate:.0%} is under {min_pass:.0%}")
