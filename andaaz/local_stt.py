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


def _run(model, audio, language: str):
    segments, info = model.transcribe(audio, language=WHISPER_LANG.get(language), task="transcribe",
                                      initial_prompt=KITCHEN_PROMPT, vad_filter=True, beam_size=5)
    # segments is lazy: the real work (and any GPU error) happens while we read it, so read it here
    return " ".join(s.text.strip() for s in segments).strip(), info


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
        text, info = _run(model, audio, language)
    except Exception as err:  # noqa: BLE001
        if device == "cpu" or not re.search(r"cuda|cublas|cudnn|gpu|\.dll", str(err), re.I):
            raise
        on_status("The GPU isn't set up for Whisper, so listening on the CPU instead...")
        text, info = _run(_model(settings.whisper_model, "cpu"), audio, language)
    if not text:
        raise RuntimeError("We couldn't hear any words in this recording. Try again closer to the speaker, "
                           "with less background noise.")
    lang_note = f"{info.language} (Whisper, on this laptop)"
    from .translit import has_devanagari, to_roman
    if has_devanagari(text):  # the kitchen table and the family read Roman Hinglish
        text, lang_note = to_roman(text), lang_note + ", written in Roman letters"
    return {"text": text, "language": lang_note, "job": "local"}
