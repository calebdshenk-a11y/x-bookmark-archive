#!/usr/bin/env python3
"""Serve the local UI and expose safe local rebuild/tag-edit APIs."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
APP_DATA = ROOT / "app" / "bookmarks.json"
SAMPLE_APP_DATA = ROOT / "app" / "bookmarks.sample.json"
OVERRIDES_PATH = ROOT / "data" / "overrides" / "bookmark_overrides.json"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    tmp.replace(path)


def clean_tags(tags: Any) -> list[str]:
    if not isinstance(tags, list):
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        value = " ".join(str(tag or "").strip().split())
        key = value.lower()
        if value and key not in seen:
            cleaned.append(value)
            seen.add(key)
    return cleaned


def run_pipeline() -> None:
    commands = [
        ["python3", "scripts/normalize.py"],
        ["python3", "scripts/enrich.py"],
        ["python3", "scripts/build_db.py"],
        ["python3", "scripts/export.py"],
    ]
    for command in commands:
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)


def mark_bookmark_hidden(tweet_id: str) -> dict[str, Any]:
    overrides = read_json(OVERRIDES_PATH, {"bookmarks": {}})
    bookmarks = overrides.setdefault("bookmarks", {})
    existing = bookmarks.get(tweet_id)
    if not isinstance(existing, dict):
        existing = {}
    existing.update(
        {
            "deleted": True,
            "updated_at": now_iso(),
            "source": "local_ui",
        }
    )
    bookmarks[tweet_id] = existing
    write_json(OVERRIDES_PATH, overrides)
    return existing


def app_data() -> dict[str, Any]:
    if APP_DATA.exists():
        return read_json(APP_DATA, {})
    return read_json(SAMPLE_APP_DATA, {})


def status_payload() -> dict[str, Any]:
    data = app_data()
    overrides = read_json(OVERRIDES_PATH, {"bookmarks": {}})
    bookmark_overrides = overrides.get("bookmarks") or {}
    return {
        "mode": "local_snapshot",
        "auto_updates_from_x": False,
        "message": "This is a local snapshot. Rebuild refreshes raw files, tag edits, and local hidden-record overrides; new X bookmarks still need a fresh read-only capture.",
        "count": data.get("count", 0),
        "bookmark_count": data.get("count", 0),
        "generated_at": data.get("generated_at", ""),
        "override_count": len(bookmark_overrides),
        "deleted_count": sum(1 for override in bookmark_overrides.values() if isinstance(override, dict) and override.get("deleted")),
        "raw_file_count": len(list((ROOT / "data" / "raw").glob("*.json"))),
    }


class BookmarkHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if not length:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")
        return payload

    def do_GET(self) -> None:  # noqa: N802 - stdlib method name
        if self.path == "/api/status":
            self._send_json(status_payload())
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802 - stdlib method name
        try:
            if self.path == "/api/rebuild":
                run_pipeline()
                self._send_json({"ok": True, "status": status_payload()})
                return
            if self.path == "/api/bookmark-tags":
                payload = self._read_body()
                tweet_id = str(payload.get("tweet_id") or "").strip()
                tags = clean_tags(payload.get("tags"))
                if not tweet_id:
                    self._send_json({"ok": False, "error": "Missing tweet_id."}, HTTPStatus.BAD_REQUEST)
                    return
                overrides = read_json(OVERRIDES_PATH, {"bookmarks": {}})
                overrides.setdefault("bookmarks", {})
                overrides["bookmarks"][tweet_id] = {
                    "set_tags": tags,
                    "updated_at": now_iso(),
                    "source": "local_ui",
                }
                write_json(OVERRIDES_PATH, overrides)
                run_pipeline()
                self._send_json({"ok": True, "tweet_id": tweet_id, "tags": tags, "status": status_payload()})
                return
            if self.path == "/api/bookmark-delete":
                payload = self._read_body()
                tweet_id = str(payload.get("tweet_id") or "").strip()
                if not tweet_id:
                    self._send_json({"ok": False, "error": "Missing tweet_id."}, HTTPStatus.BAD_REQUEST)
                    return
                override = mark_bookmark_hidden(tweet_id)
                run_pipeline()
                self._send_json(
                    {
                        "ok": True,
                        "tweet_id": tweet_id,
                        "hidden": True,
                        "override": override,
                        "message": "Bookmark hidden locally. Your X account was not changed.",
                        "status": status_payload(),
                    }
                )
                return
            self._send_json({"ok": False, "error": "Unknown API route."}, HTTPStatus.NOT_FOUND)
        except subprocess.CalledProcessError as error:
            self._send_json(
                {"ok": False, "error": "Pipeline failed.", "stderr": error.stderr, "stdout": error.stdout},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )
        except Exception as error:  # noqa: BLE001 - local API should surface errors as JSON
            self._send_json({"ok": False, "error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), BookmarkHandler)
    print(f"Serving the local UI at http://{args.host}:{args.port}/app/")
    print("Local API enabled for rebuilds and tag edits.")
    server.serve_forever()


if __name__ == "__main__":
    main()
