#!/usr/bin/env python3
"""Create CSV, JSON, Markdown, URL, OPML, and UI data exports."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IN_PATH = ROOT / "data" / "processed" / "bookmarks.enriched.json"
EXPORT_DIR = ROOT / "data" / "exports"
APP_DIR = ROOT / "app"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


CSV_FIELDS = [
    "tweet_id",
    "canonical_url",
    "author_handle",
    "author_display_name",
    "tweet_text",
    "tweet_created_at",
    "bookmark_collected_at",
    "bookmark_source",
    "media_type",
    "media_items",
    "content_type",
    "quoted_tweet_url",
    "quoted_tweet_text",
    "quoted_author_handle",
    "language",
    "summary",
    "reading_priority",
    "availability",
    "extraction_confidence",
    "topic_tags",
    "outbound_urls",
    "raw_ref",
]


def load_bookmarks(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return payload.get("bookmarks", [])


def write_csv(bookmarks: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for item in bookmarks:
            row = {}
            for field in CSV_FIELDS:
                value = item.get(field)
                if isinstance(value, (list, dict)):
                    value = json.dumps(value, ensure_ascii=False)
                row[field] = value or ""
            writer.writerow(row)


def write_markdown(bookmarks: list[dict], path: Path) -> None:
    lines = ["# X/Twitter Bookmark Reading List", ""]
    for item in bookmarks:
        title = item.get("summary") or item.get("tweet_text") or item.get("canonical_url")
        lines.append(f"- [{title}]({item.get('canonical_url')})")
        meta = ", ".join(filter(None, [item.get("author_handle"), item.get("content_type"), item.get("reading_priority")]))
        if meta:
            lines.append(f"  - {meta}")
        tags = ", ".join(item.get("topic_tags") or [])
        if tags:
            lines.append(f"  - Tags: {tags}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_urls(bookmarks: list[dict], path: Path) -> None:
    urls = [item.get("canonical_url") for item in bookmarks if item.get("canonical_url")]
    path.write_text("\n".join(urls) + "\n", encoding="utf-8")


def write_opml(bookmarks: list[dict], path: Path) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head><title>X/Twitter Bookmarks</title></head>",
        "  <body>",
    ]
    for item in bookmarks:
        text = html.escape(item.get("summary") or item.get("tweet_text") or item.get("canonical_url") or "")
        url = html.escape(item.get("canonical_url") or "")
        lines.append(f'    <outline text="{text}" type="link" url="{url}" />')
    lines += ["  </body>", "</opml>"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_app_data(bookmarks: list[dict]) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    tags = sorted({tag for item in bookmarks for tag in (item.get("topic_tags") or [])})
    authors = {}
    for item in bookmarks:
        handle = item.get("author_handle") or ""
        if not handle:
            continue
        entry = authors.setdefault(handle, {"handle": handle, "display_name": item.get("author_display_name") or "", "count": 0})
        entry["count"] += 1
    payload = {
        "generated_at": now_iso(),
        "count": len(bookmarks),
        "tags": tags,
        "authors": sorted(authors.values(), key=lambda x: (-x["count"], x["handle"].lower())),
        "bookmarks": bookmarks,
    }
    (APP_DIR / "bookmarks.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=IN_PATH)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"Missing {args.input}; run enrich.py first.")
    bookmarks = load_bookmarks(args.input)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(bookmarks, EXPORT_DIR / "bookmarks.csv")
    (EXPORT_DIR / "bookmarks.json").write_text(json.dumps(bookmarks, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(bookmarks, EXPORT_DIR / "reading-list.md")
    write_urls(bookmarks, EXPORT_DIR / "urls.txt")
    write_opml(bookmarks, EXPORT_DIR / "bookmarks.opml")
    write_app_data(bookmarks)
    print(f"Wrote exports for {len(bookmarks)} bookmarks to {EXPORT_DIR} and {APP_DIR / 'bookmarks.json'}")


if __name__ == "__main__":
    main()
