# X Bookmark Archive

A local-first framework for turning your X/Twitter bookmarks into a browsable database with metadata, tags, authors, dates, links, summaries, exports, and a clean local UI.

This repository is a public template. It contains only synthetic sample records. It does not include anyone's real bookmarks, raw captures, overrides, exports, SQLite database, cookies, tokens, passwords, or session data.

Hat tip: this project was prompted by [this tweet from Vie McCoy](https://x.com/viemccoy/status/2060642931187515644?s=20).

## What It Does

- Captures bookmark data from the rendered X bookmarks page using a copy-paste console extractor.
- Saves raw captures locally before any processing.
- Normalizes and deduplicates records across captures.
- Adds simple local summaries, topic tags, content labels, and reading priorities.
- Builds a SQLite database.
- Exports CSV, JSON, Markdown, URL list, and OPML files.
- Serves a local UI for searching, filtering, browsing authors/tags, editing tags, and hiding records locally.

## Privacy Model

This project is designed to keep your account safer than a hosted scraper:

- No credentials, cookies, tokens, or browser profiles are stored.
- The app does not automatically scrape X in the background.
- The app does not like, repost, follow, DM, post, or change your X account.
- "Hide from local archive" only writes a local override and rebuilds local files.
- Generated private data is ignored by Git by default.

Review `.gitignore` before publishing your own fork. Your personal files should stay untracked:

- `data/raw/*.json`
- `data/processed/`
- `data/exports/`
- `data/overrides/*.json`
- `app/bookmarks.json`
- `bookmarks.sqlite`

## Quick Start

Run the included synthetic demo:

```bash
./run.sh
```

Open:

```text
http://127.0.0.1:8787/app/
```

The demo is generated from `data/raw/sample_bookmarks.json`. The UI also includes a static fallback at `app/bookmarks.sample.json`, so the page can show sample data before you create your own `app/bookmarks.json`.

## Capture Your Own Bookmarks

1. Open `https://x.com/i/bookmarks` in a browser where you are already logged in.
2. Open DevTools Console.
3. Paste the contents of `scripts/browser_console_extract.js`.
4. Move the downloaded `x_bookmarks_console_*.json` file into `data/raw/`.
5. Run:

```bash
./run.sh
```

For larger captures, set options in the console before pasting the extractor:

```js
window.__X_BOOKMARK_TARGET__ = 500;
window.__X_BOOKMARK_MAX_SCROLLS__ = 160;
window.__X_BOOKMARK_DELAY_MS__ = 1800;
window.__X_BOOKMARK_INCLUDE_HTML__ = false;
```

The extractor scrolls conservatively, deduplicates during the run, and stops after repeated scrolls with no new items.

## Editing Tags

Open a bookmark in the UI, add or remove tag chips, then click `Save tags to local database`.

Tag edits are written to:

```text
data/overrides/bookmark_overrides.json
```

That file is ignored by Git. The UI rebuilds the local database and exports after saving tags.

## Refreshing

This is a local snapshot. New bookmarks on X require a fresh read-only capture. After adding new raw files to `data/raw/`, click `Rebuild local DB` in the UI or rerun:

```bash
./run.sh
```

Local tag edits and hidden-record overrides are kept separate from raw captures, so rebuilds do not wipe your hand-edited tags.

## Keyboard Shortcuts

Shortcuts fire only when you are not typing in an input, textarea, select, button, link, or contenteditable field.

- `j`: next bookmark
- `k`: previous bookmark
- `/`: focus search
- `t`: focus the selected bookmark's tag editor, or the sidebar tag filter if nothing is selected
- `s`: save tags for the selected bookmark
- `Backspace`: hide the selected bookmark locally after confirmation
- `Esc`: blur the current control and return focus to the bookmark list

## Project Layout

```text
x-bookmark-archive/
  README.md
  app/
    index.html
    app.js
    styles.css
    bookmarks.sample.json
  data/
    raw/
      sample_bookmarks.json
    overrides/
  scripts/
    browser_console_extract.js
    normalize.py
    enrich.py
    build_db.py
    export.py
    local_server.py
  run.sh
```

## Outputs

Generated private outputs are ignored by Git:

- `bookmarks.sqlite`
- `data/processed/bookmarks.normalized.json`
- `data/processed/bookmarks.enriched.json`
- `data/exports/bookmarks.csv`
- `data/exports/bookmarks.json`
- `data/exports/reading-list.md`
- `data/exports/urls.txt`
- `data/exports/bookmarks.opml`
- `app/bookmarks.json`
- `data/overrides/bookmark_overrides.json`

## License

MIT
