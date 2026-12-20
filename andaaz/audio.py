"""Make any phone voice note something the speech-to-text can read.

WhatsApp voice notes come as .opus (Ogg), forwarded audio as .m4a/.aac/.mp3, some phones record .3gp or
.amr, and a file saved from a share sheet may have no extension at all. We look at the first bytes to
see what the file really is, and convert the few formats Amazon Transcribe can't read into WAV.
"""

from __future__ import annotations

import io
from pathlib import Path

# Formats Amazon Transcribe reads directly (opus is Ogg inside)
DIRECT = {"mp3", "mp4", "m4a", "wav", "flac", "ogg", "opus", "amr", "webm"}


def sniff(data: bytes) -> str | None:
    """The real format, from the file's first bytes."""
    head = data[:16]
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"fLaC"):
        return "flac"
    if head.startswith(b"#!AMR"):
        return "amr"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if data[4:8] == b"ftyp":
        brand = data[8:12]
        return "3gp" if brand.startswith(b"3g") else "m4a"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xF6 == 0xF2):
        return "mp3"  # MPEG audio frame
    if len(head) > 1 and head[0] == 0xFF and head[1] & 0xF6 == 0xF0:
        return "aac"  # ADTS AAC
    return None


def to_wav(data: bytes) -> bytes:
    """Any audio PyAV can open -> 16 kHz mono WAV."""
    try:
        import av
    except ImportError as e:  # pragma: no cover - av is in requirements.txt
        raise ValueError("This kind of audio needs one more install: pip install av") from e
    import wave
    out = io.BytesIO()
    with av.open(io.BytesIO(data), mode="r") as container, wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            for f in resampler.resample(frame):
                w.writeframes(f.to_ndarray().tobytes())
    return out.getvalue()


def prepare(data: bytes, filename: str) -> tuple[bytes, str]:
    """(audio bytes, a file name whose extension Transcribe reads). Raises ValueError with a plain message."""
    if not data:
        raise ValueError("That file is empty. Try sharing the voice note again.")
    stem = Path(filename or "voice-note").stem or "voice-note"
    ext = Path(filename or "").suffix.lower().lstrip(".")
    real = sniff(data) or ext
    if real in DIRECT:
        return data, f"{stem}.{'ogg' if real == 'opus' else real}"
    try:
        return to_wav(data), f"{stem}.wav"
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001 - any decode error means it isn't audio we can read
        raise ValueError("We couldn't read this file as audio. Please pick the voice note itself "
                         "(WhatsApp saves it as .opus).") from e
