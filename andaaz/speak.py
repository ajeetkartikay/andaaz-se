"""Read a recipe step aloud with Amazon Polly, for hands-free cooking (Cook mode)."""

from __future__ import annotations

import functools

import boto3

from .config import settings


@functools.lru_cache(maxsize=128)
def speak(text: str) -> bytes:
    """MP3 bytes of `text` in an Indian voice that handles Hindi, Hinglish and English."""
    polly = boto3.client("polly", region_name=settings.region)
    text = text[:2900]  # Polly's limit is 3000 characters
    try:
        out = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Kajal", Engine="neural",
                                      LanguageCode="hi-IN")
    except Exception:  # neural voice not available -> standard bilingual voice
        out = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Aditi", LanguageCode="hi-IN")
    return out["AudioStream"].read()


def step_script(number: int, instruction: str, cue: str | None) -> str:
    return f"Step {number}. {instruction}" + (f" It's ready when: {cue}" if cue else "")
