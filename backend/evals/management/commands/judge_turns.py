"""Score recent answers with the larger model (LLM as judge): faithfulness to the evidence and relevance.

    python manage.py judge_turns              # up to 50 answers not judged yet
    python manage.py judge_turns --limit 200

Run it on a schedule. Scores are stored on each chatbot.TurnTrace; /api/evals/summary/ averages them.
"""
import time

from django.core.management.base import BaseCommand

from evals import services


class Command(BaseCommand):
    help = "Judge recent chat answers for faithfulness and relevance."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, limit=50, **options):
        done = failed = 0
        for trace in services.unjudged(limit):
            for attempt in (1, 2):
                try:
                    services.judge(trace)
                    done += 1
                    break
                except Exception as error:  # a rate limit: wait once
                    if attempt == 2:
                        failed += 1
                        self.stderr.write(f"trace {trace.pk}: {type(error).__name__}")
                    else:
                        time.sleep(10)
        self.stdout.write(f"judged {done}, failed {failed}")
