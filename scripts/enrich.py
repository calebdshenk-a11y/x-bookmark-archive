#!/usr/bin/env python3
"""Add local heuristic summaries, topics, and content labels."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = ROOT / "data" / "processed"
IN_PATH = PROCESSED_DIR / "bookmarks.normalized.json"
OUT_PATH = PROCESSED_DIR / "bookmarks.enriched.json"
OVERRIDES_PATH = ROOT / "data" / "overrides" / "bookmark_overrides.json"

TOPIC_KEYWORDS = {
    "politics": ["election", "senate", "congress", "policy", "government", "minister", "mayor"],
    "economics": ["economy", "growth", "gdp", "inflation", "trade", "market", "housing", "wage"],
    "abundance / YIMBY": ["yimby", "zoning", "housing", "construction", "permitting", "abundance"],
    "law": ["court", "legal", "law", "judge", "supreme court", "constitution"],
    "international": ["global", "world", "country", "border", "foreign", "migration", "language"],
    "development": ["development", "ngo", "volunteer", "community", "nonprofit", "grant"],
    "accounting / tax": ["tax", "accounting", "audit", "invoice", "budget", "refund"],
    "literature": ["novel", "poem", "literature", "book", "essay", "author"],
    "religion / theology": ["god", "church", "theology", "religion", "christian", "faith"],
    "philosophy": ["philosophy", "ethics", "rawls", "consciousness", "moral"],
    "AI / technology": ["ai", "model", "llm", "software", "tech", "github", "python", "javascript"],
    "health / fitness": ["health", "fitness", "exercise", "diet", "sleep", "muscle"],
    "humor": ["lol", "funny", "joke", "meme", "haha", "lmao"],
    "personal reference": ["guide", "how to", "reference", "tips", "checklist"],
    "writing ideas": ["writing", "essay", "draft", "blog", "substack"],
    "travel": ["travel", "flight", "hotel", "city", "country", "trip"],
    "tools / productivity": ["tool", "workflow", "productivity", "automation", "app", "cli"],
    "education": ["school", "student", "teaching", "education", "course", "learn"],
}

PLACE_WORDS = ["United States", "Europe", "Asia", "Africa", "Latin America"]


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sentence_summary(text: str, url_count: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return "Saved bookmark with limited recoverable text."
    first = re.split(r"(?<=[.!?])\s+", text)[0]
    if len(first) > 220:
        first = first[:217].rstrip() + "..."
    if url_count and len(first) < 150:
        first += " Includes outbound link."
    return first


def keyword_in_text(keyword: str, haystack: str) -> bool:
    escaped = re.escape(keyword.lower()).replace(r"\ ", r"\s+").replace(r"\-", r"[-\s]")
    return re.search(rf"(?<![a-z0-9_]){escaped}(?![a-z0-9_])", haystack) is not None


def detect_language(text: str) -> str:
    lower = f" {text.lower()} "
    spanish_hits = sum(word in lower for word in [" el ", " la ", " que ", " de ", " en ", " los ", " una "])
    portuguese_hits = sum(word in lower for word in [" nao ", " uma ", " que ", " de ", " em ", " para "])
    english_hits = sum(word in lower for word in [" the ", " and ", " of ", " to ", " in ", " that "])
    if spanish_hits >= 3 and spanish_hits >= english_hits:
        return "es"
    if portuguese_hits >= 3 and portuguese_hits > english_hits:
        return "pt"
    if english_hits >= 2:
        return "en"
    return "unknown"


def topic_tags(text: str, urls: list[str]) -> list[str]:
    haystack = (text + " " + " ".join(urls)).lower()
    tags = []
    for tag, keywords in TOPIC_KEYWORDS.items():
        if any(keyword_in_text(keyword, haystack) for keyword in keywords):
            tags.append(tag)
    if not tags:
        tags.append("miscellaneous")
    return list(dict.fromkeys(tags))[:6]


def content_type(record: dict) -> str:
    text = (record.get("tweet_text") or "").lower()
    urls = record.get("outbound_urls") or []
    domains = " ".join(urlparse(url).netloc.lower() for url in urls)
    if "paper" in text or "arxiv" in domains or "pdf" in text:
        return "paper"
    if "thread" in text or record.get("is_thread_candidate"):
        return "thread"
    if any(word in text for word in ["joke", "funny", "lol", "meme", "lmao"]):
        return "joke"
    if "github" in domains or "tool" in text or "app" in text:
        return "tool"
    if any(word in domains for word in ["nytimes", "washingtonpost", "bbc", "reuters", "apnews", "theatlantic"]):
        return "news"
    if urls:
        return "essay"
    if record.get("media_type") in {"image", "video", "gif"}:
        return record.get("media_type")
    return "other"


def reading_priority(record: dict, ctype: str, tags: list[str]) -> str:
    text = (record.get("tweet_text") or "").lower()
    if ctype in {"paper", "thread", "tool"} or any(tag in tags for tag in ["AI / technology", "economics", "international"]):
        return "high"
    if any(word in text for word in ["guide", "important", "read", "bookmark", "reference"]):
        return "high"
    if ctype in {"joke", "gif", "video"}:
        return "low"
    return "medium"


def extract_mentions(text: str) -> list[str]:
    return sorted(set(re.findall(r"@[A-Za-z0-9_]{1,20}", text or "")))


def enrich_record(record: dict) -> dict:
    enriched = dict(record)
    urls = record.get("outbound_urls") or []
    text = record.get("tweet_text") or ""
    tags = topic_tags(text, urls)
    ctype = content_type(record)
    enriched.update(
        {
            "short_summary": sentence_summary(text, len(urls)),
            "summary": sentence_summary(text, len(urls)),
            "topic_tags": tags,
            "people_mentioned": extract_mentions(text),
            "organizations_mentioned": [],
            "places_mentioned": [place for place in PLACE_WORDS if place.lower() in text.lower()],
            "why_saved_guess": f"Likely saved for {tags[0]} reference.",
            "reading_priority": reading_priority(record, ctype, tags),
            "content_type": ctype,
            "author_category": "",
            "archived_snapshot_path": "",
            "language": record.get("language") or detect_language(text),
            "updated_at": now_iso(),
        }
    )
    return enriched


def normalize_tag(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def load_overrides(path: Path = OVERRIDES_PATH) -> dict:
    if not path.exists():
        return {"bookmarks": {}}
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if not isinstance(payload, dict):
        return {"bookmarks": {}}
    payload.setdefault("bookmarks", {})
    return payload


def apply_overrides(record: dict, overrides: dict) -> dict:
    override = (overrides.get("bookmarks") or {}).get(record.get("tweet_id")) or {}
    if not isinstance(override, dict):
        return record
    tags = [normalize_tag(tag) for tag in record.get("topic_tags") or [] if normalize_tag(tag)]
    if "set_tags" in override:
        tags = [normalize_tag(tag) for tag in override.get("set_tags") or [] if normalize_tag(tag)]
    else:
        remove = {normalize_tag(tag).lower() for tag in override.get("remove_tags") or [] if normalize_tag(tag)}
        tags = [tag for tag in tags if tag.lower() not in remove]
        for tag in override.get("add_tags") or []:
            clean = normalize_tag(tag)
            if clean and clean.lower() not in {existing.lower() for existing in tags}:
                tags.append(clean)
    if not tags:
        tags = ["miscellaneous"]
    record["topic_tags"] = tags
    if override:
        note = normalize_tag(override.get("note") or "")
        record["user_override"] = True
        if note:
            record["user_override_note"] = note
    return record


def is_deleted(record: dict, overrides: dict) -> bool:
    override = (overrides.get("bookmarks") or {}).get(record.get("tweet_id")) or {}
    return isinstance(override, dict) and bool(override.get("deleted"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=IN_PATH)
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"Missing {args.input}; run normalize.py first.")
    with args.input.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    overrides = load_overrides()
    bookmarks = [
        apply_overrides(enrich_record(record), overrides)
        for record in payload.get("bookmarks", [])
        if not is_deleted(record, overrides)
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "generated_at": now_iso(),
                "count": len(bookmarks),
                "bookmarks": bookmarks,
            },
            fh,
            ensure_ascii=False,
            indent=2,
        )
    print(f"Wrote {len(bookmarks)} enriched bookmarks to {args.out}")


if __name__ == "__main__":
    main()
