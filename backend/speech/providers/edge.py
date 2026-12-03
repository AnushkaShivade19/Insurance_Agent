"""Free text-to-speech fallback. Unofficial, so it is never the first choice."""
import asyncio

from core import languages

try:
    import edge_tts
except ImportError:  # optional dependency
    edge_tts = None


def available():
    return edge_tts is not None


def supports(operation, language):
    return bool(languages.LANGUAGES[language].edge_voice) if language in languages.LANGUAGES else False


async def _collect(text, voice):
    chunks = []
    async for chunk in edge_tts.Communicate(text, voice).stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def synthesize(text, language):
    voice = languages.get(language).edge_voice
    if not voice:
        raise ValueError(f"No edge voice for {language}")
    audio = asyncio.run(asyncio.wait_for(_collect(text, voice), timeout=20))
    if not audio:
        raise ValueError("Empty audio")
    return audio, "audio/mpeg"
