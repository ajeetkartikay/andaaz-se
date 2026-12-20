"""Read a recipe step aloud with Amazon Polly, for hands-free cooking (Cook mode)."""

from __future__ import annotations

import functools

import boto3

from .config import settings


def voice_language(output_language: str) -> str:
    """English recipes are read in Indian English ("Step one"), Hindi and Hinglish ones in Hindi."""
    return "en-IN" if output_language == "english" else "hi-IN"


@functools.lru_cache(maxsize=128)
def speak(text: str, language: str = "hi-IN") -> bytes:
    """MP3 bytes of `text` in Kajal/Aditi, Indian voices that speak both Hindi and Indian English."""
    polly = boto3.client("polly", region_name=settings.region)
    text = text[:2900]  # Polly's limit is 3000 characters
    try:
        out = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Kajal", Engine="neural",
                                      LanguageCode=language)
    except Exception:  # neural voice not available -> standard bilingual voice
        out = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Aditi", LanguageCode=language)
    return out["AudioStream"].read()


_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
          "seventeen eighteen nineteen twenty").split()


def step_script(number: int, instruction: str, cue: str | None, output_language: str = "english") -> str:
    """What Cook mode reads aloud. In English the number is a word, so no voice says "step ek"."""
    if output_language == "english":
        n = _WORDS[number] if 0 <= number < len(_WORDS) else str(number)
        return f"Step {n}. {instruction}" + (f" It's ready when {cue[:1].lower() + cue[1:]}." if cue else "")
    if output_language == "hindi":
        return f"Step {number}. {instruction}" + (f" Taiyaar tab, jab: {cue}" if cue else "")
    return f"Step {number}. {instruction}" + (f" Ready tab, jab: {cue}" if cue else "")
