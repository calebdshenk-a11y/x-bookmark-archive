#!/usr/bin/env python3
"""Normalize raw bookmark extraction files into one deduplicated JSON file."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
OUT_PATH = PROCESSED_DIR / "bookmarks.normalized.json"

STATUS_RE = re.compile(r"https?://(?:x|twitter)\.com/([^/?#]+)/status/(\d+)")
MEDIA_URL_RE = re.compile(r"https://pbs\.twimg\.com/(?:media|ext_tw_video_thumb)/[^\"'<>\s)]+")


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def canonical_url(handle: str | None, tweet_id: str | None, fallback: str = "") -> str:
    if handle and tweet_id:
        return f"https://x.com/{handle}/status/{tweet_id}"
    if fallback:
        match = STATUS_RE.search(fallback)
        if match:
            return f"https://x.com/{match.group(1)}/status/{match.group(2)}"
        return fallback
    if tweet_id:
        return f"https://x.com/i/status/{tweet_id}"
    return ""


def status_parts(value: str | None) -> tuple[str, str]:
    if not value:
        return "", ""
    match = STATUS_RE.search(value)
    if not match:
        return "", ""
    return match.group(1), match.group(2)


def clean_text(value: Any) -> str:
    return re.sub(r"[ \t]+\n", "\n", str(value or "")).strip()


def normalize_media_items(value: Any) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or item.get("src") or item.get("preview_url") or "").strip()
            if not url:
                continue
            items.append(
                {
                    "type": str(item.get("type") or item.get("media_type") or "image"),
                    "url": url,
                    "preview_url": str(item.get("preview_url") or url),
                    "alt_text": clean_text(item.get("alt_text") or item.get("alt") or ""),
                }
            )
    return dedupe_media(items)


def media_items_from_html(raw_html: str) -> list[dict[str, str]]:
    if not raw_html:
        return []
    decoded = html.unescape(raw_html)
    items = []
    for url in MEDIA_URL_RE.findall(decoded):
        clean = url.replace("&amp;", "&")
        media_type = "video" if "ext_tw_video_thumb" in clean else "image"
        items.append({"type": media_type, "url": clean, "preview_url": clean, "alt_text": ""})
    return dedupe_media(items)


def dedupe_media(items: list[dict[str, str]]) -> list[dict[str, str]]:
    seen = set()
    deduped = []
    for item in items:
        key = item.get("preview_url") or item.get("url")
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def normalize_browser_record(record: dict[str, Any], raw_file: Path) -> dict[str, Any]:
    handle, tweet_id = status_parts(record.get("canonical_url") or record.get("url") or "")
    handle = record.get("author_handle") or handle
    tweet_id = str(record.get("tweet_id") or record.get("status_id") or tweet_id or "")
    url = canonical_url(handle, tweet_id, record.get("canonical_url") or record.get("url") or "")
    raw_ref = str(raw_file.relative_to(ROOT))
    outbound_urls = record.get("outbound_urls") or []
    if isinstance(outbound_urls, str):
        outbound_urls = [outbound_urls]
    media_items = normalize_media_items(record.get("media_items")) or media_items_from_html(record.get("raw_html") or "")
    return {
        "bookmark_id": record.get("bookmark_id") or "",
        "tweet_id": tweet_id,
        "status_id": tweet_id,
        "canonical_url": url,
        "author_display_name": clean_text(record.get("author_display_name")),
        "author_handle": handle or "",
        "author_profile_url": record.get("author_profile_url") or (f"https://x.com/{handle}" if handle else ""),
        "tweet_text": clean_text(record.get("tweet_text") or record.get("text")),
        "tweet_created_at": record.get("tweet_created_at") or record.get("time") or "",
        "bookmark_collected_at": record.get("bookmark_collected_at") or "",
        "bookmark_source": record.get("bookmark_source") or "browser_dom",
        "media_type": record.get("media_type") or record.get("media") or "unknown",
        "media_items": media_items,
        "outbound_urls": list(dict.fromkeys(outbound_urls)),
        "quoted_tweet_url": record.get("quoted_tweet_url") or "",
        "quoted_tweet_text": clean_text(record.get("quoted_tweet_text")),
        "quoted_author_handle": clean_text(record.get("quoted_author_handle")),
        "quoted_author_display_name": clean_text(record.get("quoted_author_display_name")),
        "reply_to_url": record.get("reply_to_url") or "",
        "is_thread_candidate": bool(record.get("is_thread_candidate")),
        "language": record.get("language") or "",
        "raw_json_path": record.get("raw_json_path") or raw_ref,
        "raw_html_path": record.get("raw_html_path") or "",
        "extraction_confidence": record.get("extraction_confidence") or ("medium" if tweet_id else "low"),
        "extraction_notes": record.get("extraction_notes") or "",
        "availability": record.get("availability") or "unknown",
        "raw_ref": raw_ref,
        "raw_refs": [raw_ref],
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }


def archive_tweet_to_record(item: dict[str, Any], raw_file: Path) -> dict[str, Any] | None:
    tweet = item.get("tweet") if isinstance(item.get("tweet"), dict) else item
    if not isinstance(tweet, dict):
        return None
    tweet_id = str(tweet.get("id_str") or tweet.get("id") or tweet.get("tweetId") or tweet.get("tweet_id") or "")
    text = tweet.get("full_text") or tweet.get("text") or tweet.get("tweet_text") or ""
    created = tweet.get("created_at") or tweet.get("createdAt") or ""
    entities = tweet.get("entities") or {}
    urls = []
    for url_obj in entities.get("urls") or []:
        if isinstance(url_obj, dict):
            urls.append(url_obj.get("expanded_url") or url_obj.get("url") or "")
    handle = ""
    user = tweet.get("user") or {}
    if isinstance(user, dict):
        handle = user.get("screen_name") or user.get("screenName") or ""
    raw_ref = str(raw_file.relative_to(ROOT))
    if not tweet_id and not text:
        return None
    return {
        "bookmark_id": item.get("bookmark_id") or item.get("bookmarkId") or "",
        "tweet_id": tweet_id,
        "status_id": tweet_id,
        "canonical_url": canonical_url(handle, tweet_id),
        "author_display_name": clean_text(user.get("name") if isinstance(user, dict) else ""),
        "author_handle": handle,
        "author_profile_url": f"https://x.com/{handle}" if handle else "",
        "tweet_text": clean_text(text),
        "tweet_created_at": created,
        "bookmark_collected_at": "",
        "bookmark_source": "archive",
        "media_type": "unknown",
        "media_items": [],
        "outbound_urls": [url for url in urls if url],
        "quoted_tweet_url": "",
        "quoted_tweet_text": "",
        "quoted_author_handle": "",
        "quoted_author_display_name": "",
        "reply_to_url": "",
        "is_thread_candidate": False,
        "language": tweet.get("lang") or "",
        "raw_json_path": raw_ref,
        "raw_html_path": "",
        "extraction_confidence": "high" if tweet_id and text else "medium",
        "extraction_notes": "Extracted from local X/Twitter archive member.",
        "availability": "unknown",
        "raw_ref": raw_ref,
        "raw_refs": [raw_ref],
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }


def walk_json(value: Any) -> Iterable[Any]:
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def iter_raw_records(raw_file: Path) -> Iterable[dict[str, Any]]:
    with raw_file.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    source = payload.get("source") if isinstance(payload, dict) else ""
    if isinstance(payload, dict) and source in {
        "browser_dom",
        "browser_dom_console",
        "browser_dom_chrome_refresh",
        "browser_dom_pilot_scroll",
        "browser_dom_bookmarklet_pilot",
    }:
        for record in payload.get("records") or payload.get("rows") or []:
            if isinstance(record, dict):
                yield normalize_browser_record(record, raw_file)
        return

    if isinstance(payload, dict) and source == "archive":
        for member in payload.get("members") or []:
            data = member.get("data") if isinstance(member, dict) else None
            for item in walk_json(data):
                if isinstance(item, dict) and ("tweet" in item or "full_text" in item or "tweetId" in item):
                    record = archive_tweet_to_record(item, raw_file)
                    if record:
                        yield record
        return

    for item in walk_json(payload):
        if isinstance(item, dict) and ("tweet_id" in item or "canonical_url" in item or "url" in item):
            yield normalize_browser_record(item, raw_file)


def merge_record(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = dict(existing)
    for key, value in incoming.items():
        if key == "raw_refs":
            merged[key] = list(dict.fromkeys((merged.get(key) or []) + (value or [])))
        elif key == "outbound_urls":
            merged[key] = list(dict.fromkeys((merged.get(key) or []) + (value or [])))
        elif key == "media_items":
            merged[key] = dedupe_media((merged.get(key) or []) + (value or []))
        elif not merged.get(key) and value:
            merged[key] = value
        elif key == "extraction_confidence":
            order = {"low": 0, "medium": 1, "high": 2}
            if order.get(str(value), 0) > order.get(str(merged.get(key)), 0):
                merged[key] = value
    merged["updated_at"] = now_iso()
    return merged


def normalize(raw_dir: Path = RAW_DIR, out_path: Path = OUT_PATH) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    raw_files = sorted(raw_dir.glob("*.json"))
    for raw_file in raw_files:
        for record in iter_raw_records(raw_file):
            key = record.get("tweet_id") or record.get("canonical_url")
            if not key:
                key = f"{record.get('raw_ref')}:{len(records)}"
            if key in records:
                records[key] = merge_record(records[key], record)
            else:
                records[key] = record

    normalized = sorted(
        records.values(),
        key=lambda item: (item.get("tweet_created_at") or item.get("bookmark_collected_at") or ""),
        reverse=True,
    )
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "generated_at": now_iso(),
                "source_raw_files": [str(path.relative_to(ROOT)) for path in raw_files],
                "count": len(normalized),
                "bookmarks": normalized,
            },
            fh,
            ensure_ascii=False,
            indent=2,
        )
    return normalized


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    args = parser.parse_args()
    records = normalize(args.raw_dir, args.out)
    print(f"Wrote {len(records)} normalized bookmarks to {args.out}")


if __name__ == "__main__":
    main()
