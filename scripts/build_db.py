#!/usr/bin/env python3
"""Build the SQLite database from enriched bookmark JSON."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
IN_PATH = ROOT / "data" / "processed" / "bookmarks.enriched.json"
DB_PATH = ROOT / "bookmarks.sqlite"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


SCHEMA = """
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS bookmark_tags;
DROP TABLE IF EXISTS tags;
DROP TABLE IF EXISTS media_items;
DROP TABLE IF EXISTS urls;
DROP TABLE IF EXISTS authors;
DROP TABLE IF EXISTS bookmarks_fts;
DROP TABLE IF EXISTS bookmarks;

CREATE TABLE bookmarks (
  id INTEGER PRIMARY KEY,
  tweet_id TEXT UNIQUE,
  canonical_url TEXT,
  author_handle TEXT,
  author_display_name TEXT,
  author_profile_url TEXT,
  tweet_text TEXT,
  tweet_created_at TEXT,
  bookmark_collected_at TEXT,
  source TEXT,
  media_type TEXT,
  content_type TEXT,
  quoted_tweet_url TEXT,
  quoted_tweet_text TEXT,
  quoted_author_handle TEXT,
  language TEXT,
  summary TEXT,
  reading_priority TEXT,
  availability TEXT,
  extraction_confidence TEXT,
  extraction_notes TEXT,
  raw_ref TEXT,
  created_at TEXT,
  updated_at TEXT
);

CREATE TABLE media_items (
  id INTEGER PRIMARY KEY,
  bookmark_id INTEGER,
  type TEXT,
  url TEXT,
  preview_url TEXT,
  alt_text TEXT,
  FOREIGN KEY(bookmark_id) REFERENCES bookmarks(id) ON DELETE CASCADE
);

CREATE TABLE urls (
  id INTEGER PRIMARY KEY,
  bookmark_id INTEGER,
  url TEXT,
  expanded_url TEXT,
  title TEXT,
  domain TEXT,
  FOREIGN KEY(bookmark_id) REFERENCES bookmarks(id) ON DELETE CASCADE
);

CREATE TABLE tags (
  id INTEGER PRIMARY KEY,
  name TEXT UNIQUE
);

CREATE TABLE bookmark_tags (
  bookmark_id INTEGER,
  tag_id INTEGER,
  UNIQUE(bookmark_id, tag_id),
  FOREIGN KEY(bookmark_id) REFERENCES bookmarks(id) ON DELETE CASCADE,
  FOREIGN KEY(tag_id) REFERENCES tags(id) ON DELETE CASCADE
);

CREATE TABLE authors (
  id INTEGER PRIMARY KEY,
  handle TEXT UNIQUE,
  display_name TEXT,
  profile_url TEXT,
  bookmark_count INTEGER
);

CREATE INDEX idx_bookmarks_tweet_id ON bookmarks(tweet_id);
CREATE INDEX idx_bookmarks_author_handle ON bookmarks(author_handle);
CREATE INDEX idx_bookmarks_tweet_created_at ON bookmarks(tweet_created_at);
CREATE INDEX idx_bookmarks_content_type ON bookmarks(content_type);
CREATE INDEX idx_bookmarks_media_type ON bookmarks(media_type);
CREATE INDEX idx_media_items_bookmark_id ON media_items(bookmark_id);
CREATE INDEX idx_urls_bookmark_id ON urls(bookmark_id);
CREATE INDEX idx_tags_name ON tags(name);
CREATE INDEX idx_bookmark_tags_tag_id ON bookmark_tags(tag_id);
"""


def build(input_path: Path, db_path: Path) -> int:
    with input_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    bookmarks = payload.get("bookmarks", [])
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    for record in bookmarks:
        created = record.get("created_at") or now_iso()
        updated = record.get("updated_at") or created
        cur = conn.execute(
            """
            INSERT INTO bookmarks (
              tweet_id, canonical_url, author_handle, author_display_name, author_profile_url,
              tweet_text, tweet_created_at, bookmark_collected_at, source, media_type,
              content_type, quoted_tweet_url, quoted_tweet_text, quoted_author_handle,
              language, summary, reading_priority, availability,
              extraction_confidence, extraction_notes, raw_ref, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.get("tweet_id"),
                record.get("canonical_url"),
                record.get("author_handle"),
                record.get("author_display_name"),
                record.get("author_profile_url"),
                record.get("tweet_text"),
                record.get("tweet_created_at"),
                record.get("bookmark_collected_at"),
                record.get("bookmark_source"),
                record.get("media_type"),
                record.get("content_type"),
                record.get("quoted_tweet_url"),
                record.get("quoted_tweet_text"),
                record.get("quoted_author_handle"),
                record.get("language"),
                record.get("summary") or record.get("short_summary"),
                record.get("reading_priority"),
                record.get("availability"),
                record.get("extraction_confidence"),
                record.get("extraction_notes"),
                ";".join(record.get("raw_refs") or [record.get("raw_ref") or record.get("raw_json_path") or ""]),
                created,
                updated,
            ),
        )
        bookmark_id = cur.lastrowid
        for media in record.get("media_items") or []:
            conn.execute(
                "INSERT INTO media_items (bookmark_id, type, url, preview_url, alt_text) VALUES (?, ?, ?, ?, ?)",
                (
                    bookmark_id,
                    media.get("type"),
                    media.get("url"),
                    media.get("preview_url"),
                    media.get("alt_text"),
                ),
            )
        for url in record.get("outbound_urls") or []:
            conn.execute(
                "INSERT INTO urls (bookmark_id, url, expanded_url, title, domain) VALUES (?, ?, ?, ?, ?)",
                (bookmark_id, url, url, "", urlparse(url).netloc),
            )
        for tag in record.get("topic_tags") or []:
            conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag,))
            tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (tag,)).fetchone()[0]
            conn.execute("INSERT OR IGNORE INTO bookmark_tags (bookmark_id, tag_id) VALUES (?, ?)", (bookmark_id, tag_id))

    conn.execute(
        """
        INSERT INTO authors (handle, display_name, profile_url, bookmark_count)
        SELECT author_handle, MAX(author_display_name), MAX(author_profile_url), COUNT(*)
        FROM bookmarks
        WHERE author_handle IS NOT NULL AND author_handle != ''
        GROUP BY author_handle
        """
    )

    try:
        conn.execute(
            """
            CREATE VIRTUAL TABLE bookmarks_fts USING fts5(
              tweet_text, author_handle, author_display_name, summary, content='bookmarks', content_rowid='id'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO bookmarks_fts(rowid, tweet_text, author_handle, author_display_name, summary)
            SELECT id, tweet_text, author_handle, author_display_name, summary FROM bookmarks
            """
        )
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()
    return len(bookmarks)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=IN_PATH)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()
    if not args.input.exists():
        raise SystemExit(f"Missing {args.input}; run enrich.py first.")
    count = build(args.input, args.db)
    print(f"Wrote {count} bookmarks to {args.db}")


if __name__ == "__main__":
    main()
