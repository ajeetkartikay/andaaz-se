"""Make a test voice note from the sample transcript with Amazon Polly (Hindi voice).

Use it to check your AWS setup before you record a real one:
    python scripts/make_sample_audio.py      ->  samples/gajar_halwa_sample.mp3
"""
import sys
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from andaaz.config import settings  # noqa: E402

text = (ROOT / "samples" / "gajar_halwa_transcript.txt").read_text().strip()
polly = boto3.client("polly", region_name=settings.region)
try:
    audio = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Kajal", Engine="neural",
                                    LanguageCode="hi-IN")
except Exception:  # Kajal neural not in this region -> standard bilingual voice
    audio = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId="Aditi", LanguageCode="hi-IN")
out = ROOT / "samples" / "gajar_halwa_sample.mp3"
out.write_bytes(audio["AudioStream"].read())
print(f"Saved {out}. Upload it in the app's 'Upload a voice note' tab.")
