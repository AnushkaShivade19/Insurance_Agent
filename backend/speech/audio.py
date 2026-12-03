"""Turns any recording a phone makes (M4A, AAC, 3GP, WebM, Ogg) into the 16 kHz mono WAV every provider reads."""
import io
import wave

MAX_SECONDS = 60
RATE = 16000


def to_wav(data):
    import av

    pcm = bytearray()
    with av.open(io.BytesIO(data)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError("The recording has no sound.")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        for frame in container.decode(stream):
            for part in resampler.resample(frame):
                pcm += bytes(part.planes[0])[: part.samples * 2]
            if len(pcm) > MAX_SECONDS * RATE * 2:
                raise ValueError("The recording is too long.")
        for part in resampler.resample(None):
            pcm += bytes(part.planes[0])[: part.samples * 2]
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(bytes(pcm))
    return out.getvalue()
