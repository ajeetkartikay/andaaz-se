"""The family cookbook: every recipe saved, with a link the family can open.

AWS mode: Amazon DynamoDB (table from ANDAAZ_TABLE, created by deploy/andaaz-se.yaml).
Local and demo mode: JSON files in ./cookbook (nothing leaves the laptop).

We keep the recipe and her transcript (the decoder and the Ask-dadi loop need it), never the audio.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from .config import settings
from .schema import Recipe

LOCAL_DIR = Path(os.getenv("ANDAAZ_COOKBOOK_DIR", Path(__file__).resolve().parent.parent / "cookbook"))
_ID = re.compile(r"^[A-Za-z0-9_-]{6,24}$")


@dataclass
class Entry:
    id: str
    title: str
    created: int          # unix seconds
    recipe: Recipe | None = None
    transcript: str = ""
    model: str = ""


def _table():
    import boto3
    return boto3.resource("dynamodb", region_name=settings.region).Table(settings.table)


def backend() -> str:
    return "dynamodb" if settings.table and not settings.local and not settings.mock else "local"


def new_id() -> str:
    return secrets.token_urlsafe(6)  # 8 characters, hard to guess


def same_id(recipe: Recipe, transcript: str) -> str:
    """The same voice note and title always get the same id, so saving twice never makes two cards."""
    h = hashlib.sha256(f"{recipe.title.strip().lower()}\n{transcript.strip()}".encode("utf-8")).hexdigest()
    return "r" + h[:11]


def save(recipe: Recipe, transcript: str, model: str = "", recipe_id: str | None = None) -> str:
    """Save (or update) a recipe. Returns its id."""
    rid = recipe_id if recipe_id and _ID.match(recipe_id) else same_id(recipe, transcript)
    item = {"id": rid, "title": recipe.title[:200], "created": int(time.time()),
            "recipe": recipe.model_dump_json(), "transcript": transcript[:20000], "model": model[:100]}
    if backend() == "dynamodb":
        _table().put_item(Item=item)
    else:
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        (LOCAL_DIR / f"{rid}.json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
    return rid


def _entry(item: dict) -> Entry:
    return Entry(id=item["id"], title=item.get("title", ""), created=int(item.get("created", 0)),
                 recipe=Recipe.model_validate_json(item["recipe"]) if item.get("recipe") else None,
                 transcript=item.get("transcript", ""), model=item.get("model", ""))


def get(recipe_id: str) -> Entry | None:
    if not recipe_id or not _ID.match(recipe_id):
        return None
    if backend() == "dynamodb":
        item = _table().get_item(Key={"id": recipe_id}).get("Item")
    else:
        f = LOCAL_DIR / f"{recipe_id}.json"
        item = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    return _entry(item) if item else None


def recent(limit: int = 20) -> list[Entry]:
    """Newest first. Titles only (no recipe body), for the cookbook list."""
    if backend() == "dynamodb":
        items, kw = [], {"ProjectionExpression": "id, title, created"}
        while True:  # a family cookbook is small; a scan is fine
            page = _table().scan(**kw)
            items += page.get("Items", [])
            if "LastEvaluatedKey" not in page or len(items) >= 500:
                break
            kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    else:
        items = []
        if LOCAL_DIR.exists():
            for f in LOCAL_DIR.glob("*.json"):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                    items.append({"id": d["id"], "title": d.get("title", ""), "created": d.get("created", 0)})
                except (ValueError, KeyError):
                    continue
    items.sort(key=lambda i: int(i.get("created", 0)), reverse=True)
    seen, unique = set(), []
    for i in items:  # older copies of the same recipe (saved twice before) show once: the newest
        t = " ".join(str(i.get("title", "")).lower().split())
        if t in seen:
            continue
        seen.add(t)
        unique.append(i)
    return [Entry(id=i["id"], title=i.get("title", ""), created=int(i.get("created", 0))) for i in unique[:limit]]


def share_url(recipe_id: str, base: str | None = None) -> str:
    """The link to send the family. ANDAAZ_PUBLIC_URL (the CloudFront link) wins; else the page's own address."""
    base = (os.getenv("ANDAAZ_PUBLIC_URL") or base or "").rstrip("/")
    return f"{base}/?r={recipe_id}" if base else f"?r={recipe_id}"
