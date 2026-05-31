const state = {
  all: [],
  filtered: [],
  selectedId: null,
  visibleLimit: 60,
  view: "bookmarks",
  knownTags: [],
};

const els = {
  meta: document.getElementById("datasetMeta"),
  count: document.getElementById("resultCount"),
  list: document.getElementById("bookmarkList"),
  detail: document.getElementById("detailPanel"),
  loadMore: document.getElementById("loadMoreButton"),
  search: document.getElementById("searchInput"),
  tag: document.getElementById("tagFilter"),
  content: document.getElementById("contentFilter"),
  author: document.getElementById("authorFilter"),
  media: document.getElementById("mediaFilter"),
  availability: document.getElementById("availabilityFilter"),
  priority: document.getElementById("priorityFilter"),
  from: document.getElementById("fromDate"),
  to: document.getElementById("toDate"),
  sort: document.getElementById("sortSelect"),
  random: document.getElementById("randomButton"),
  reset: document.getElementById("resetButton"),
  authors: document.getElementById("authorIndex"),
  tags: document.getElementById("tagIndex"),
  sync: document.getElementById("syncStatus"),
  reload: document.getElementById("reloadButton"),
  rebuild: document.getElementById("rebuildButton"),
};

els.list.tabIndex = -1;

function text(value) {
  return String(value || "");
}

function dateOnly(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toISOString().slice(0, 10);
}

function fieldSet(items, getter) {
  return [...new Set(items.map(getter).filter(Boolean))].sort((a, b) => a.localeCompare(b));
}

function fillSelect(el, values, label = "All") {
  el.innerHTML = "";
  const first = document.createElement("option");
  first.value = "";
  first.textContent = label;
  el.appendChild(first);
  values.forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    el.appendChild(option);
  });
}

function searchable(item) {
  return [
    item.tweet_text,
    item.author_handle,
    item.author_display_name,
    item.summary,
    item.short_summary,
    item.canonical_url,
    ...(item.topic_tags || []),
    ...(item.outbound_urls || []),
  ]
    .join(" ")
    .toLowerCase();
}

function passesFilters(item) {
  const q = els.search.value.trim().toLowerCase();
  if (q && !searchable(item).includes(q)) return false;
  if (els.tag.value && !(item.topic_tags || []).includes(els.tag.value)) return false;
  if (els.content.value && item.content_type !== els.content.value) return false;
  if (els.author.value && item.author_handle !== els.author.value) return false;
  if (els.media.value && item.media_type !== els.media.value) return false;
  if (els.availability.value && item.availability !== els.availability.value) return false;
  if (els.priority.value && item.reading_priority !== els.priority.value) return false;
  const day = dateOnly(item.tweet_created_at);
  if (els.from.value && day && day < els.from.value) return false;
  if (els.to.value && day && day > els.to.value) return false;
  return true;
}

function sortItems(items) {
  const mode = els.sort.value;
  const clone = [...items];
  if (mode === "oldest") {
    clone.sort((a, b) => text(a.tweet_created_at).localeCompare(text(b.tweet_created_at)));
  } else if (mode === "author") {
    clone.sort((a, b) => text(a.author_handle).localeCompare(text(b.author_handle)) || text(b.tweet_created_at).localeCompare(text(a.tweet_created_at)));
  } else if (mode === "collected") {
    clone.sort((a, b) => text(b.bookmark_collected_at).localeCompare(text(a.bookmark_collected_at)));
  } else {
    clone.sort((a, b) => text(b.tweet_created_at).localeCompare(text(a.tweet_created_at)));
  }
  return clone;
}

function applyFilters() {
  state.filtered = sortItems(state.all.filter(passesFilters));
  state.visibleLimit = 60;
  render();
}

function tagHtml(tags) {
  return (tags || []).map((tag) => `<span class="chip">${escapeHtml(tag)}</span>`).join("");
}

function tagKey(tag) {
  return text(tag).trim().toLowerCase();
}

function cleanTagList(tags) {
  const cleaned = [];
  const seen = new Set();
  (tags || []).forEach((tag) => {
    const value = text(tag).replace(/\s+/g, " ").trim();
    const key = tagKey(value);
    if (value && !seen.has(key)) {
      cleaned.push(value);
      seen.add(key);
    }
  });
  return cleaned;
}

function tagOptionHtml(tags) {
  return cleanTagList(tags)
    .sort((a, b) => a.localeCompare(b))
    .map((tag) => `<option value="${escapeHtml(tag)}"></option>`)
    .join("");
}

function editableTagHtml(tags) {
  return cleanTagList(tags)
    .map(
      (tag) => `
        <span class="chip editable-tag" data-tag="${escapeHtml(tag)}">
          <span>${escapeHtml(tag)}</span>
          <button class="remove-tag-button" type="button" data-tag="${escapeHtml(tag)}" aria-label="Remove ${escapeHtml(tag)} tag">x</button>
        </span>
      `,
    )
    .join("");
}

function readEditorTags() {
  return cleanTagList(
    [...document.querySelectorAll("#editableTags .editable-tag")].map((node) => node.dataset.tag),
  );
}

function writeEditorTags(tags) {
  const holder = document.getElementById("editableTags");
  if (holder) holder.innerHTML = editableTagHtml(tags);
}

function addTagToEditor(value) {
  const input = document.getElementById("tagEditorInput");
  const tags = readEditorTags();
  const next = text(value).split(",").map((tag) => tag.trim()).filter(Boolean);
  writeEditorTags(cleanTagList([...tags, ...next]));
  if (input) input.value = "";
}

function addTagFromInput() {
  const input = document.getElementById("tagEditorInput");
  if (input) addTagToEditor(input.value);
}

function escapeHtml(value) {
  return text(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function compareText(value) {
  return text(value)
    .replace(/\bIncludes outbound link\.$/i, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function distinctSummary(item) {
  const summary = item.summary || item.short_summary || "";
  const body = item.tweet_text || "";
  const summaryKey = compareText(summary);
  const bodyKey = compareText(body);
  if (!summaryKey || !bodyKey) return summary;
  if (bodyKey === summaryKey || bodyKey.startsWith(summaryKey)) return "";
  return summary;
}

function tweetEmbedHtml(url) {
  if (!url) return "";
  const tweetId = text(url).match(/(?:status|statuses)\/(\d+)/)?.[1];
  const href = escapeHtml(url);
  const frame = tweetId
    ? `<iframe class="tweet-frame" title="X post ${escapeHtml(tweetId)}" src="https://platform.twitter.com/embed/Tweet.html?id=${escapeHtml(tweetId)}&dnt=true&theme=light" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>`
    : "";
  return `
    <div class="tweet-embed">
      ${frame}
      <p class="embed-fallback"><a href="${href}" target="_blank" rel="noreferrer">Open on X</a></p>
    </div>
  `;
}

function setSyncStatus(message, tone = "") {
  els.sync.textContent = message;
  els.sync.dataset.tone = tone;
}

function isTypingTarget(target) {
  if (!(target instanceof Element)) return false;
  return Boolean(
    target.closest('input, textarea, select, button, a, [contenteditable="true"], [contenteditable=""], [role="textbox"]'),
  );
}

function selectedIndex() {
  return state.filtered.findIndex((item) => item.tweet_id === state.selectedId);
}

function selectedCard() {
  return [...els.list.querySelectorAll(".bookmark-card[data-id]")].find((node) => node.dataset.id === state.selectedId);
}

function selectBookmarkByOffset(delta) {
  if (!state.filtered.length) return;
  const current = selectedIndex();
  const lastVisible = Math.max(0, Math.min(state.visibleLimit, state.filtered.length) - 1);
  let next = current + delta;
  if (current === -1) next = delta > 0 ? 0 : lastVisible;
  next = Math.max(0, Math.min(state.filtered.length - 1, next));
  if (next >= state.visibleLimit) {
    state.visibleLimit = Math.min(state.filtered.length, Math.ceil((next + 1) / 60) * 60);
  }
  selectBookmark(state.filtered[next].tweet_id);
  selectedCard()?.scrollIntoView({ block: "nearest" });
}

function focusTagEditor() {
  if (state.selectedId) {
    const input = document.getElementById("tagEditorInput");
    if (input) {
      input.focus();
      return;
    }
  }
  els.tag.focus();
}

function blurToBookmarkList() {
  if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  els.list.focus({ preventScroll: true });
}

function card(item) {
  const selected = item.tweet_id === state.selectedId ? " selected" : "";
  const title = item.author_display_name || item.author_handle || "Unknown author";
  const body = item.tweet_text || "No tweet text recovered.";
  const summary = distinctSummary(item);
  return `
    <article class="bookmark-card${selected}" data-id="${escapeHtml(item.tweet_id)}">
      <h3>${escapeHtml(title)} <span class="muted">@${escapeHtml(item.author_handle)}</span></h3>
      <div class="card-meta">
        <span class="meta-pill">${escapeHtml(dateOnly(item.tweet_created_at) || "undated")}</span>
        <span class="meta-pill">${escapeHtml(item.content_type || "other")}</span>
        <span class="meta-pill">${escapeHtml(item.media_type || "unknown")}</span>
        <span class="meta-pill">${escapeHtml(item.reading_priority || "medium")}</span>
      </div>
      <p class="tweet-text">${escapeHtml(body)}</p>
      ${summary ? `<p class="summary">${escapeHtml(summary)}</p>` : ""}
      <div class="card-meta">${tagHtml(item.topic_tags)}</div>
    </article>
  `;
}

function renderBookmarks() {
  const visible = state.filtered.slice(0, state.visibleLimit);
  els.list.innerHTML = visible.map(card).join("") || `<div class="bookmark-card"><h3>No matching bookmarks</h3><p>Try clearing a filter or search term.</p></div>`;
  els.loadMore.hidden = state.visibleLimit >= state.filtered.length;
  els.list.querySelectorAll(".bookmark-card[data-id]").forEach((node) => {
    node.addEventListener("click", () => selectBookmark(node.dataset.id));
  });
}

function renderIndexes() {
  const authorCounts = new Map();
  const tagCounts = new Map();
  state.all.forEach((item) => {
    if (item.author_handle) authorCounts.set(item.author_handle, (authorCounts.get(item.author_handle) || 0) + 1);
    (item.topic_tags || []).forEach((tag) => tagCounts.set(tag, (tagCounts.get(tag) || 0) + 1));
  });
  els.authors.innerHTML = [...authorCounts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([handle, count]) => `<button class="index-item" data-author="${escapeHtml(handle)}"><h3>@${escapeHtml(handle)}</h3><p>${count} bookmarks</p></button>`)
    .join("");
  els.tags.innerHTML = [...tagCounts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([tag, count]) => `<button class="index-item" data-tag="${escapeHtml(tag)}"><h3>${escapeHtml(tag)}</h3><p>${count} bookmarks</p></button>`)
    .join("");
  els.authors.querySelectorAll("[data-author]").forEach((node) => {
    node.addEventListener("click", () => {
      els.author.value = node.dataset.author;
      switchView("bookmarks");
      applyFilters();
    });
  });
  els.tags.querySelectorAll("[data-tag]").forEach((node) => {
    node.addEventListener("click", () => {
      els.tag.value = node.dataset.tag;
      switchView("bookmarks");
      applyFilters();
    });
  });
}

function renderDetail(item) {
  if (!item) {
    els.detail.innerHTML = `<div class="empty-detail"><h2>Select a bookmark</h2><p>Details, links, tags, and raw extraction notes appear here.</p></div>`;
    return;
  }
  const summary = distinctSummary(item);
  const links = (item.outbound_urls || []).map((url) => `<li><a href="${escapeHtml(url)}" target="_blank" rel="noreferrer">${escapeHtml(url)}</a></li>`).join("");
  const mediaItems = (item.media_items || []).filter((media) => media.preview_url || media.url);
  const media = mediaItems
    .map((media) => {
      const src = escapeHtml(media.preview_url || media.url);
      const alt = escapeHtml(media.alt_text || `${media.type || "media"} preview`);
      return `<a class="media-preview" href="${escapeHtml(media.url || media.preview_url)}" target="_blank" rel="noreferrer"><img src="${src}" alt="${alt}" loading="lazy" /></a>`;
    })
    .join("");
  const expectedMedia = ["image", "video", "gif"].includes(text(item.media_type).toLowerCase());
  const mediaFallback = expectedMedia && !media
    ? `<p class="media-note">No local media preview was captured for this older record. The full tweet preview or original link may still show it.</p>`
    : "";
  const quote = item.quoted_tweet_url || item.quoted_tweet_text
    ? `
      <section class="detail-section">
        <h3>Quoted tweet</h3>
        ${item.quoted_tweet_text ? `<p class="tweet-text">${escapeHtml(item.quoted_tweet_text)}</p>` : ""}
        ${item.quoted_tweet_url ? tweetEmbedHtml(item.quoted_tweet_url) : ""}
      </section>
    `
    : "";
  els.detail.innerHTML = `
    <div class="detail-card">
      <div>
        <h2>${escapeHtml(item.author_display_name || item.author_handle || "Unknown author")}</h2>
        <p>@${escapeHtml(item.author_handle)} · ${escapeHtml(dateOnly(item.tweet_created_at) || "undated")}</p>
      </div>
      <div class="detail-meta">
        <span class="meta-pill">${escapeHtml(item.content_type || "other")}</span>
        <span class="meta-pill">${escapeHtml(item.media_type || "unknown")}</span>
        <span class="meta-pill">${escapeHtml(item.availability || "unknown")}</span>
        <span class="meta-pill">${escapeHtml(item.extraction_confidence || "medium")}</span>
      </div>
      <section class="detail-section">
        <h3>Tweet</h3>
        <p class="tweet-text">${escapeHtml(item.tweet_text || "No tweet text recovered.")}</p>
      </section>
      <section class="detail-section">
        <h3>Full tweet</h3>
        ${tweetEmbedHtml(item.canonical_url)}
      </section>
      ${summary ? `<section class="detail-section"><h3>Summary</h3><p>${escapeHtml(summary)}</p></section>` : ""}
      ${media || mediaFallback ? `<section class="detail-section"><h3>Media preview</h3>${media ? `<div class="media-grid">${media}</div>` : ""}${mediaFallback}</section>` : ""}
      ${quote}
      <section class="detail-section">
        <h3>Tags</h3>
        <div class="card-meta">${tagHtml(item.topic_tags)}</div>
      </section>
      <section class="detail-section">
        <h3>Edit tags</h3>
        <div id="editableTags" class="editable-tags">${editableTagHtml(item.topic_tags)}</div>
        <label class="tag-editor">
          <span>Add tag</span>
          <input id="tagEditorInput" type="text" list="tagSuggestionList" placeholder="Start typing a tag" autocomplete="off" />
        </label>
        <datalist id="tagSuggestionList">${tagOptionHtml(state.knownTags)}</datalist>
        <button id="addTagButton" class="secondary-action" type="button">Add tag</button>
        <button id="saveTagsButton" class="save-tags" type="button">Save tags to local database</button>
        <p id="tagEditMessage" class="tag-message"></p>
      </section>
      <section class="detail-section danger-zone">
        <h3>Local archive action</h3>
        <button id="removeBookmarkButton" class="remove-bookmark" type="button">Hide from local archive</button>
        <p>Hides this record in your local database. It does not change your X account.</p>
      </section>
      <section class="detail-section">
        <h3>Original</h3>
        <p><a href="${escapeHtml(item.canonical_url)}" target="_blank" rel="noreferrer">${escapeHtml(item.canonical_url)}</a></p>
      </section>
      <section class="detail-section">
        <h3>Outbound links</h3>
        ${links ? `<ul>${links}</ul>` : "<p>No outbound links recovered.</p>"}
      </section>
      <section class="detail-section">
        <h3>Extraction notes</h3>
        <div class="raw-notes">${escapeHtml([item.extraction_notes, item.raw_ref || item.raw_json_path].filter(Boolean).join("\n"))}</div>
      </section>
    </div>
  `;
}

function render() {
  els.count.textContent = `${state.filtered.length} bookmark${state.filtered.length === 1 ? "" : "s"}`;
  renderBookmarks();
  renderIndexes();
  renderDetail(state.all.find((item) => item.tweet_id === state.selectedId));
}

function selectBookmark(id) {
  state.selectedId = id;
  render();
}

function switchView(view) {
  state.view = view;
  document.querySelectorAll(".tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.view === view));
  document.querySelectorAll(".view").forEach((panel) => panel.classList.remove("active"));
  document.getElementById(`${view}View`).classList.add("active");
}

function resetFilters() {
  [els.search, els.tag, els.content, els.author, els.media, els.availability, els.priority, els.from, els.to].forEach((el) => {
    el.value = "";
  });
  els.sort.value = "newest";
  applyFilters();
}

function currentFilterValues() {
  return {
    search: els.search.value,
    tag: els.tag.value,
    content: els.content.value,
    author: els.author.value,
    media: els.media.value,
    availability: els.availability.value,
    priority: els.priority.value,
    from: els.from.value,
    to: els.to.value,
    sort: els.sort.value,
  };
}

function restoreFilterValues(values) {
  if (!values) return;
  els.search.value = values.search || "";
  els.tag.value = values.tag || "";
  els.content.value = values.content || "";
  els.author.value = values.author || "";
  els.media.value = values.media || "";
  els.availability.value = values.availability || "";
  els.priority.value = values.priority || "";
  els.from.value = values.from || "";
  els.to.value = values.to || "";
  els.sort.value = values.sort || "newest";
}

async function refreshStatus() {
  try {
    const res = await fetch("../api/status", { cache: "no-store" });
    if (!res.ok) throw new Error("API unavailable");
    const data = await res.json();
    setSyncStatus(`${data.bookmark_count} local records. Tag edits and hidden records stay on this computer.`);
  } catch (_) {
    setSyncStatus("Static mode: viewing sample data. Tag saving, hiding, and rebuilds require ./run.sh.");
  }
}

async function fetchBookmarkData() {
  const attempts = ["bookmarks.json", "bookmarks.sample.json"];
  let lastError = null;
  for (const path of attempts) {
    try {
      const res = await fetch(path, { cache: "no-store" });
      if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
      return await res.json();
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError || new Error("No bookmark data found.");
}

async function loadData({ preserveFilters = false, preserveSelection = true } = {}) {
  const savedFilters = preserveFilters ? currentFilterValues() : null;
  const savedSelection = preserveSelection ? state.selectedId : null;
  try {
    const data = await fetchBookmarkData();
    state.all = data.bookmarks || [];
    state.filtered = [...state.all];
    state.knownTags = data.tags || fieldSet(state.all.flatMap((item) => item.topic_tags || []), (x) => x);
    state.selectedId = state.all.some((item) => item.tweet_id === savedSelection) ? savedSelection : null;
    els.meta.textContent = `${state.all.length} records · generated ${dateOnly(data.generated_at) || "locally"}`;
    fillSelect(els.tag, state.knownTags);
    fillSelect(els.content, fieldSet(state.all, (item) => item.content_type));
    fillSelect(els.author, fieldSet(state.all, (item) => item.author_handle));
    fillSelect(els.media, fieldSet(state.all, (item) => item.media_type));
    fillSelect(els.availability, fieldSet(state.all, (item) => item.availability));
    fillSelect(els.priority, fieldSet(state.all, (item) => item.reading_priority));
    restoreFilterValues(savedFilters);
    applyFilters();
    await refreshStatus();
  } catch (error) {
    els.meta.textContent = "No UI data found";
    els.list.innerHTML = `<div class="bookmark-card"><h3>Run the pipeline first</h3><p>${escapeHtml(error.message)}. Generate app/bookmarks.json with ./run.sh.</p></div>`;
  }
}

async function rebuildData() {
  setSyncStatus("Rebuilding local database from raw files and tag overrides...", "working");
  els.rebuild.disabled = true;
  try {
    const res = await fetch("../api/rebuild", { method: "POST" });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    await loadData({ preserveFilters: true, preserveSelection: true });
    setSyncStatus(`${data.status.bookmark_count} local records rebuilt. New X bookmarks still need a fresh read-only capture.`);
  } catch (error) {
    setSyncStatus(`Rebuild failed: ${error.message}. Run ./run.sh to enable the local rebuild API.`, "error");
  } finally {
    els.rebuild.disabled = false;
  }
}

async function saveSelectedTags() {
  const item = state.all.find((bookmark) => bookmark.tweet_id === state.selectedId);
  const message = document.getElementById("tagEditMessage");
  if (!item || !message) return;
  addTagFromInput();
  const tags = readEditorTags();
  message.textContent = "Saving tags...";
  try {
    const res = await fetch("../api/bookmark-tags", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tweet_id: item.tweet_id, tags }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    await loadData({ preserveFilters: true, preserveSelection: true });
    setSyncStatus(`Saved tags for ${item.canonical_url}. Database and exports rebuilt.`);
  } catch (error) {
    message.textContent = `Could not save tags: ${error.message}`;
  }
}

async function removeSelectedBookmark() {
  const item = state.all.find((bookmark) => bookmark.tweet_id === state.selectedId);
  if (!item) return;
  const confirmed = window.confirm("Hide this bookmark from your local archive? This does not change your X account.");
  if (!confirmed) return;
  setSyncStatus("Hiding bookmark locally...", "working");
  try {
    const res = await fetch("../api/bookmark-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tweet_id: item.tweet_id, canonical_url: item.canonical_url }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    state.selectedId = null;
    await loadData({ preserveFilters: true, preserveSelection: false });
    setSyncStatus(`${data.status.bookmark_count} local records. Bookmark hidden locally; X was not changed.`);
  } catch (error) {
    setSyncStatus(`Could not hide bookmark: ${error.message}`, "error");
  }
}

[els.search, els.tag, els.content, els.author, els.media, els.availability, els.priority, els.from, els.to, els.sort].forEach((el) => {
  el.addEventListener("input", applyFilters);
});

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => switchView(tab.dataset.view));
});

els.loadMore.addEventListener("click", () => {
  state.visibleLimit += 60;
  render();
});

els.random.addEventListener("click", () => {
  const pool = state.filtered.length ? state.filtered : state.all;
  if (!pool.length) return;
  const item = pool[Math.floor(Math.random() * pool.length)];
  selectBookmark(item.tweet_id);
});

els.reset.addEventListener("click", resetFilters);
els.reload.addEventListener("click", () => loadData({ preserveFilters: true, preserveSelection: true }));
els.rebuild.addEventListener("click", rebuildData);
els.detail.addEventListener("click", (event) => {
  const target = event.target;
  if (!target) return;
  if (target.id === "saveTagsButton") {
    saveSelectedTags();
  } else if (target.id === "addTagButton") {
    addTagFromInput();
  } else if (target.id === "removeBookmarkButton") {
    removeSelectedBookmark();
  } else if (target.classList.contains("remove-tag-button")) {
    const removeKey = tagKey(target.dataset.tag);
    writeEditorTags(readEditorTags().filter((tag) => tagKey(tag) !== removeKey));
  }
});

els.detail.addEventListener("keydown", (event) => {
  if (event.target && event.target.id === "tagEditorInput" && (event.key === "Enter" || event.key === ",")) {
    event.preventDefault();
    addTagFromInput();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.key === "Escape") {
    event.preventDefault();
    blurToBookmarkList();
    return;
  }
  if (isTypingTarget(event.target)) return;

  const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
  if (key === "j") {
    event.preventDefault();
    selectBookmarkByOffset(1);
  } else if (key === "k") {
    event.preventDefault();
    selectBookmarkByOffset(-1);
  } else if (key === "/") {
    event.preventDefault();
    els.search.focus();
  } else if (key === "t") {
    event.preventDefault();
    focusTagEditor();
  } else if (key === "s") {
    event.preventDefault();
    saveSelectedTags();
  } else if (event.key === "Backspace" && !event.repeat) {
    event.preventDefault();
    removeSelectedBookmark();
  }
});

loadData();
