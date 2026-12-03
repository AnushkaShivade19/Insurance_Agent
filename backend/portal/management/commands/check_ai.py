import sys

from django.conf import settings
from django.core.management.base import BaseCommand

from core import llm
from knowledge import embeddings
from speech.providers import bhashini, edge, sarvam


class Command(BaseCommand):
    help = "Make one small live call to every AI service that has a key, and report which ones work."

    def handle(self, *args, **options):
        for stream in (sys.stdout, sys.stderr):  # Windows consoles cannot print Hindi by default
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        if not settings.LLM_KEYS:
            self.stdout.write(self.style.WARNING("SKIP  Language model: no key. Set LLM_API_KEY in .env"))
        for role in ("router", "agent"):
            for model, key in llm.models(role):
                self.probe(f"{role.title()} model {model}", True,
                           lambda model=model, key=key: llm.text_of(llm.chat_model(model, key).invoke("Reply with the word ok")))
        speech = b""
        self.probe(f"Embeddings {settings.EMBEDDING_MODEL}", embeddings.available(),
                   lambda: f"{len(embeddings.embed_documents([('test', 'crop insurance'), ('test', 'cattle')])[0])} dimensions")

        def sarvam_tts():
            nonlocal speech
            speech, _ = sarvam.synthesize("नमस्ते, मुझे फसल बीमा चाहिए।", "hi")
            return f"{len(speech)} bytes of audio"

        self.probe(f"Sarvam text to speech ({settings.SARVAM_TTS_MODEL})", sarvam.available(), sarvam_tts)
        self.probe(f"Sarvam speech to text ({settings.SARVAM_STT_MODEL})", sarvam.available() and bool(speech),
                   lambda: sarvam.transcribe(speech, "audio/mpeg", "test.mp3", "hi")[0])
        self.probe("Sarvam translation", sarvam.available(), lambda: sarvam.translate("Crop insurance", "en", "mr"))

        voice = b""

        def bhashini_tts():
            nonlocal voice
            voice, _ = bhashini.synthesize("नमस्ते, मुझे फसल बीमा चाहिए।", "hi")
            return f"{len(voice)} bytes of audio"

        self.probe("Bhashini text to speech", bhashini.available(), bhashini_tts)
        self.probe("Bhashini speech to text", bhashini.available() and bool(voice),
                   lambda: bhashini.transcribe(voice, "audio/mpeg", "test.mp3", "hi")[0])
        self.probe("Bhashini translation", bhashini.available(), lambda: bhashini.translate("Crop insurance", "en", "hi"))
        self.probe("Edge text to speech (free fallback)", edge.available(),
                   lambda: f"{len(edge.synthesize('नमस्ते', 'hi')[0])} bytes of audio")

    def probe(self, name, configured, call):
        if not configured:
            self.stdout.write(self.style.WARNING(f"SKIP  {name}: not configured"))
            return
        try:
            self.stdout.write(self.style.SUCCESS(f"OK    {name}: {call()}"))
        except Exception as error:
            self.stdout.write(self.style.ERROR(f"FAIL  {name}: {type(error).__name__}: {str(error)[:200]}"))
