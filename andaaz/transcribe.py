"""Speech to text with Amazon Transcribe (Hindi + Indian English).

Flow: upload the audio to your S3 bucket -> start a batch transcription job ->
wait -> read the transcript JSON that Transcribe wrote back to the same bucket.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import boto3

from .config import settings

# Formats Amazon Transcribe accepts for batch jobs.
SUPPORTED = {"mp3", "mp4", "m4a", "wav", "flac", "ogg", "amr", "webm"}

LANGUAGE_MODES = {
    "auto": None,              # let Transcribe pick between Hindi and Indian English
    "hindi": "hi-IN",
    "english": "en-IN",
}


def media_format(filename: str) -> str:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext == "opus":  # WhatsApp voice notes are Opus-in-Ogg
        ext = "ogg"
    if ext not in SUPPORTED:
        raise ValueError(
            f"'.{ext}' audio isn't supported. Use one of: {', '.join(sorted(SUPPORTED))} "
            "(WhatsApp voice notes .opus also work)."
        )
    return ext


def parse_transcript(result_json: dict) -> str:
    """Pull the transcript out of Transcribe's output JSON.

    If speaker labels are present (dadi + the grandchild asking questions), returns
    one line per turn like "Speaker 1: ..." so the agent can tell instructions from questions.
    """
    results = result_json["results"]
    plain = " ".join(t["transcript"] for t in results.get("transcripts", [])).strip()
    segments = [s for s in results.get("audio_segments", []) if s.get("transcript", "").strip()]
    speakers = {s.get("speaker_label") for s in segments} - {None}
    if len(speakers) < 2:
        return plain
    order = {spk: n for n, spk in enumerate(sorted(speakers, key=lambda x: (len(x), x)), 1)}
    turns: list[list] = []
    for seg in segments:
        who = order.get(seg.get("speaker_label"), 0)
        if turns and turns[-1][0] == who:
            turns[-1][1] += " " + seg["transcript"].strip()
        else:
            turns.append([who, seg["transcript"].strip()])
    return "\n".join(f"Speaker {who}: {text}" for who, text in turns)


def transcribe_audio(audio_bytes: bytes, filename: str, language: str = "auto",
                     on_status=lambda msg: None) -> dict:
    """Returns {"text": str, "language": str, "job": str}."""
    fmt = media_format(filename)
    session = boto3.Session(region_name=settings.region)
    s3 = session.client("s3")
    tx = session.client("transcribe")

    job = f"andaaz-{uuid.uuid4().hex[:12]}"
    key = f"{settings.s3_prefix}audio/{job}.{fmt}"
    on_status("Uploading voice note to Amazon S3...")
    s3.put_object(Bucket=settings.bucket, Key=key, Body=audio_bytes)

    params = dict(
        TranscriptionJobName=job,
        Media={"MediaFileUri": f"s3://{settings.bucket}/{key}"},
        MediaFormat=fmt,
        OutputBucketName=settings.bucket,
        OutputKey=f"{settings.s3_prefix}transcripts/{job}.json",
    )
    code = LANGUAGE_MODES.get(language)
    if code:
        params["LanguageCode"] = code
    else:
        # Hinglish switches language mid-sentence, so identify *multiple* languages.
        params["IdentifyMultipleLanguages"] = True
        params["LanguageOptions"] = ["hi-IN", "en-IN"]
    # Two voices are common: dadi cooking, and someone asking "kitna?".
    params["Settings"] = {"ShowSpeakerLabels": True, "MaxSpeakerLabels": 2}

    on_status("Amazon Transcribe is listening...")
    try:
        tx.start_transcription_job(**params)
    except tx.exceptions.BadRequestException:
        # Fall back to the simplest job if a feature combination isn't accepted.
        params.pop("Settings", None)
        if not code:
            params.pop("IdentifyMultipleLanguages", None)
            params["IdentifyLanguage"] = True
        tx.start_transcription_job(**params)

    deadline = time.time() + 600
    while True:
        job_info = tx.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]
        status = job_info["TranscriptionJobStatus"]
        if status == "COMPLETED":
            break
        if status == "FAILED":
            raise RuntimeError(f"Transcribe failed: {job_info.get('FailureReason', 'unknown reason')}")
        if time.time() > deadline:
            raise TimeoutError("Transcription took more than 10 minutes.")
        time.sleep(3)

    obj = s3.get_object(Bucket=settings.bucket, Key=f"{settings.s3_prefix}transcripts/{job}.json")
    text = parse_transcript(json.loads(obj["Body"].read()))
    if not text:
        raise RuntimeError("We couldn't hear any words in this recording. Try again closer to the speaker, "
                           "with less background noise (exhaust fan, pressure cooker).")
    langs = [c["LanguageCode"] for c in job_info.get("LanguageCodes", [])] or [job_info.get("LanguageCode") or code or "auto"]
    note = " + ".join(langs)
    from .translit import has_devanagari, to_roman
    from .kitchen import punctuate
    if has_devanagari(text, share=0.02):  # Transcribe writes Hindi in Devanagari; the kitchen tables read Roman
        text, note = to_roman(text), note + ", written in Roman letters"
    return {"text": punctuate(text), "language": note, "job": job}
