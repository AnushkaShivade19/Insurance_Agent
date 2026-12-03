from django.core.management.base import BaseCommand

from knowledge import embeddings, ingest


class Command(BaseCommand):
    help = "Rebuild the chatbot knowledge base and embed anything new."

    def handle(self, *args, **options):
        self.stdout.write(f"{ingest.sync_all()} chunks in the knowledge base.")
        if not embeddings.available():
            self.stdout.write(self.style.WARNING("No Gemini key: keyword search only."))
            return
        done, left = ingest.embed_missing(patient=True, report=lambda done, total: self.stdout.write(f"  {done} of {total}"))
        style = self.style.WARNING if left else self.style.SUCCESS
        self.stdout.write(style(f"Embedded {done}. Still to embed: {left}."))
