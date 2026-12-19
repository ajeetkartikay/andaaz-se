"""Settings, read from environment variables (or a .env file next to app.py)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv() -> None:
    env = Path(__file__).resolve().parent.parent / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass
class Settings:
    region: str = field(default_factory=lambda: os.getenv("AWS_REGION", "us-east-1"))
    bucket: str = field(default_factory=lambda: os.getenv("ANDAAZ_BUCKET", ""))
    # DynamoDB table for the family cookbook (AWS mode). Empty: recipes are saved in ./cookbook instead.
    table: str = field(default_factory=lambda: os.getenv("ANDAAZ_TABLE", ""))
    s3_prefix: str = field(default_factory=lambda: os.getenv("ANDAAZ_S3_PREFIX", "andaaz-se/"))
    # Tried in order. If the first isn't enabled on your account, the next one is used.
    model_ids: list[str] = field(default_factory=lambda: [
        m.strip() for m in os.getenv(
            "ANDAAZ_MODEL_IDS",
            "global.anthropic.claude-sonnet-4-6,global.amazon.nova-2-lite-v1:0",
        ).split(",") if m.strip()
    ])
    # "aws": Amazon Transcribe + Bedrock + Polly.  "local": no AWS account needed —
    # faster-whisper on your laptop + Strands Agents with Ollama (or LiteLLM) + browser voice.
    mode: str = field(default_factory=lambda: os.getenv("ANDAAZ_MODE", "aws").strip().lower())
    local_llm: str = field(default_factory=lambda: os.getenv("ANDAAZ_LLM", "ollama").strip().lower())
    ollama_host: str = field(default_factory=lambda: os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: os.getenv("ANDAAZ_OLLAMA_MODEL", "qwen3:8b"))
    litellm_model: str = field(default_factory=lambda: os.getenv("ANDAAZ_LITELLM_MODEL", "gemini/gemini-2.5-flash"))
    whisper_model: str = field(default_factory=lambda: os.getenv("ANDAAZ_WHISPER_MODEL", "small"))
    # ANDAAZ_MOCK=1 runs the whole UI with a canned recipe, no AWS calls (for trying the UI).
    mock: bool = field(default_factory=lambda: os.getenv("ANDAAZ_MOCK", "0") == "1")


    @property
    def local(self) -> bool:
        return self.mode == "local"


settings = Settings()
