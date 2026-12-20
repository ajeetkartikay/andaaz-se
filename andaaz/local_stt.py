"""Speech to text on your own laptop with faster-whisper (no AWS account, no internet after the
first model download). Used when ANDAAZ_MODE=local; the AWS path uses Amazon Transcribe."""

from __future__ import annotations

import functools
import io
import os
import re

from .config import settings

# Kitchen words nudge Whisper toward the right spelling (like a custom vocabulary).
# Whisper copies the spelling and punctuation of its prompt, so this is written the way families type
# Hinglish on WhatsApp, with the kitchen words spelt the way the kitchen table (kitchen.py) reads them.
KITCHEN_PROMPT = ("Kadhai mein thoda sa ghee garam karo, phir ek katori suji daalo aur dheemi aanch pe bhoono, "
                  "das minute, jab tak sunehra na ho jaaye aur khushboo na aane lage. Do katori doodh, aadhi katori "
                  "cheeni, chutki bhar elaichi aur ek mutthi kaju badam kishmish daal do. Gajar ka halwa, "
                  "masala chai, sarson ka saag, til ke laddoo.")

WHISPER_LANG = {"auto": None, "hindi": "hi", "english": "en"}


def decode_audio(audio_bytes: bytes):
    """Any voice note (wav, WhatsApp .opus, .m4a, .mp3...) -> 16 kHz mono float32, the way Whisper wants it.

    We decode it ourselves instead of letting faster-whisper do it, because newer PyAV versions
    (15+) dropped an option faster-whisper still passes ("unexpected keyword argument 'metadata_errors'").
    """
    import av
    import numpy as np

    chunks = []
    with av.open(io.BytesIO(audio_bytes), mode="r") as container:
        if not container.streams.audio:
            raise RuntimeError("This file has no sound in it. Try another recording.")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray())
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray())
    if not chunks:
        raise RuntimeError("We couldn't hear anything in this recording. Try again, a bit longer.")
    return (np.concatenate(chunks, axis=1).reshape(-1).astype(np.float32) / 32768.0)


@functools.lru_cache(maxsize=4)
def _model(size: str, device: str = "cpu"):
    from faster_whisper import WhisperModel  # imported lazily: only needed in local mode
    return WhisperModel(size, device=device, compute_type="int8")


def _device() -> str:
    # CPU by default: it needs nothing extra installed, and the GPU is usually busy running the
    # recipe model in Ollama. Set ANDAAZ_WHISPER_DEVICE=cuda if you have CUDA 12 + cuDNN 9 installed.
    return os.getenv("ANDAAZ_WHISPER_DEVICE", "cpu").strip().lower() or "cpu"


# What Whisper "hears" in background music or silence: YouTube outros and the like. Never a recipe.
_HALLUCINATION = re.compile(
    r"subscribe|like,? (?:and|&) share|thanks? (?:you )?for watching|bell icon|press the bell|"
    r"channel ko|video (?:ko )?like|comment (?:karke|karo|below)|see you in the next|music\]|\[music|♪", re.I)


def _keep(seg, previous: str) -> bool:
    """Drop the segments Whisper makes up: on silence or music, in repetition loops, or YouTube outros."""
    text = seg.text.strip()
    if not text or text == previous:
        return False
    if _HALLUCINATION.search(text):
        return False
    if getattr(seg, "compression_ratio", 0) > 2.4:          # "haan haan haan haan..." loops
        return False
    if getattr(seg, "no_speech_prob", 0) > 0.6 and getattr(seg, "avg_logprob", 0) < -1.0:
        return False
    return True


def _clock(sec: float) -> str:
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def _run(model, audio, language: str, on_status=lambda msg: None):
    duration = len(audio) / 16000 if hasattr(audio, "__len__") else 0
    # beam 5 always: on long, noisy notes a faster search garbles Hinglish badly (we tried)
    segments, info = model.transcribe(audio, language=WHISPER_LANG.get(language), task="transcribe",
                                      initial_prompt=KITCHEN_PROMPT, vad_filter=True, beam_size=5,
                                      condition_on_previous_text=False)
    # segments is lazy: the real work (and any GPU error) happens while we read it, so read it here
    kept: list[str] = []
    last_report = 0.0
    for seg in segments:
        if _keep(seg, kept[-1] if kept else ""):
            kept.append(seg.text.strip())
        if duration and getattr(seg, "end", 0) - last_report >= 60:
            last_report = seg.end
            on_status(f"Listening... {_clock(seg.end)} of {_clock(duration)}")
    return " ".join(kept).strip(), info


def transcribe_local(audio_bytes: bytes, filename: str, language: str = "auto",
                     on_status=lambda msg: None) -> dict:
    try:
        audio = decode_audio(audio_bytes)
    except RuntimeError:
        raise
    except Exception as err:  # noqa: BLE001
        raise RuntimeError(f"Couldn't read this audio file ({err}). Try a .wav, .mp3, .m4a or WhatsApp .opus file.") from err
    device = _device()
    on_status(f"Loading the Whisper '{settings.whisper_model}' model (the first time downloads it, ~500 MB)...")
    try:
        model = _model(settings.whisper_model, device)
        on_status("Listening on your laptop...")
        if hasattr(audio, "__len__") and len(audio) > 16000 * 180:
            on_status(f"This is a long voice note ({_clock(len(audio) / 16000)}). Listening takes a few minutes...")
        text, info = _run(model, audio, language, on_status)
    except Exception as err:  # noqa: BLE001
        if device == "cpu" or not re.search(r"cuda|cublas|cudnn|gpu|\.dll", str(err), re.I):
            raise
        on_status("The GPU isn't set up for Whisper, so listening on the CPU instead...")
        text, info = _run(_model(settings.whisper_model, "cpu"), audio, language, on_status)
    if not text:
        raise RuntimeError("We couldn't hear any words in this recording. Try again closer to the speaker, "
                           "with less background noise.")
    lang_note = f"{info.language} (Whisper, on this laptop)"
    from .translit import has_devanagari, to_roman
    if has_devanagari(text, share=0.02):  # the kitchen table and the family read Roman Hinglish
        text, lang_note = to_roman(text), lang_note + ", written in Roman letters"
    from .kitchen import punctuate
    return {"text": punctuate(text), "language": lang_note, "job": "local"}
