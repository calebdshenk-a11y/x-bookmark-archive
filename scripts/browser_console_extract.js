(async () => {
  const cfg = {
    target: Number(window.__X_BOOKMARK_TARGET__ || 20),
    maxScrolls: Number(window.__X_BOOKMARK_MAX_SCROLLS__ || 30),
    delayMs: Number(window.__X_BOOKMARK_DELAY_MS__ || 1600),
    includeHtml: window.__X_BOOKMARK_INCLUDE_HTML__ !== false
  };
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const clean = (value) => String(value || "").replace(/\s+\n/g, "\n").trim();
  const absolute = (href) => {
    try {
      return new URL(href, location.href).href;
    } catch (_) {
      return "";
    }
  };
  const seen = new Map();
  const runStartedAt = new Date().toISOString();

  function parseAuthor(userBlock, statusHandle) {
    const lines = clean(userBlock).split("\n").map((line) => line.trim()).filter(Boolean);
    const handleLine = lines.find((line) => /^@[A-Za-z0-9_]{1,20}$/.test(line));
    const handle = handleLine ? handleLine.slice(1) : statusHandle;
    const display = lines.find((line) =>
      !line.startsWith("@") &&
      line !== "." &&
      !/^\d+[smhd]$/.test(line) &&
      !/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b/.test(line)
    ) || "";
    return { handle, display };
  }

  function mediaType(article, hrefs, rawText) {
    if (article.querySelector("video,[data-testid='videoPlayer'],[data-testid='videoComponent']")) return "video";
    if (hrefs.some((href) => /\/photo\/\d+/.test(href))) return "image";
    if (/\bGIF\b|Play GIF/i.test(rawText)) return "gif";
    if (/\bPoll\b/i.test(rawText)) return "poll";
    if (hrefs.some((href) => !/https?:\/\/(x|twitter)\.com\//.test(href))) return "link";
    return "none";
  }

  function mediaItems(article) {
    const items = [];
    for (const img of Array.from(article.querySelectorAll("img[src]"))) {
      const src = img.currentSrc || img.src || "";
      if (!/pbs\.twimg\.com\/(media|ext_tw_video_thumb)\//.test(src)) continue;
      if (img.closest('[data-testid="Tweet-User-Avatar"]')) continue;
      items.push({
        type: src.includes("ext_tw_video_thumb") ? "video" : "image",
        url: src,
        preview_url: src,
        alt_text: clean(img.alt || "")
      });
    }
    for (const video of Array.from(article.querySelectorAll("video"))) {
      const poster = video.getAttribute("poster") || "";
      if (!poster) continue;
      items.push({
        type: "video",
        url: poster,
        preview_url: poster,
        alt_text: ""
      });
    }
    const seen = new Set();
    return items.filter((item) => {
      const key = item.preview_url || item.url;
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  function extractArticle(article) {
    const anchors = Array.from(article.querySelectorAll("a[href]"))
      .map((anchor) => ({
        href: absolute(anchor.getAttribute("href")),
        text: clean(anchor.innerText),
        aria: clean(anchor.getAttribute("aria-label") || "")
      }))
      .filter((item) => item.href);
    const statusHref = anchors
      .map((item) => item.href)
      .find((href) => /https?:\/\/(x|twitter)\.com\/[^/]+\/status\/\d+/.test(href) && !href.includes("/analytics"));
    if (!statusHref) return null;
    const match = statusHref.match(/https?:\/\/(?:x|twitter)\.com\/([^/]+)\/status\/(\d+)/);
    if (!match) return null;

    const statusHandle = match[1];
    const tweetId = match[2];
    const userBlock = clean(article.querySelector('[data-testid="User-Name"]')?.innerText || "");
    const author = parseAuthor(userBlock, statusHandle);
    const tweetTextNodes = Array.from(article.querySelectorAll('[data-testid="tweetText"]'));
    const tweetText = clean(tweetTextNodes[0]?.innerText || "");
    const quotedTweetText = clean(tweetTextNodes.slice(1).map((node) => node.innerText).join("\n"));
    const rawText = clean(article.innerText);
    const hrefs = anchors.map((item) => item.href);
    const canonicalUrl = `https://x.com/${author.handle || statusHandle}/status/${tweetId}`;
    const statusUrls = hrefs.filter((href) => /\/status\/\d+/.test(href) && !href.includes("/analytics"));
    const quoted = statusUrls.find((href) => !href.includes(`/status/${tweetId}`)) || "";
    const profileUrl = `https://x.com/${author.handle || statusHandle}`;
    const outbound = anchors
      .filter((item) => {
        const href = item.href;
        if (href.includes("/analytics")) return false;
        if (href === canonicalUrl || href.includes(`/status/${tweetId}`)) return false;
        if (href === profileUrl || href === profileUrl.replace("x.com", "twitter.com")) return false;
        if (/https?:\/\/(x|twitter)\.com\/[^/]+$/.test(href)) return false;
        if (/\/photo\/\d+/.test(href)) return false;
        return true;
      })
      .map((item) => item.href);
    const timeEl = article.querySelector("time");

    return {
      bookmark_id: "",
      tweet_id: tweetId,
      status_id: tweetId,
      canonical_url: canonicalUrl,
      author_display_name: author.display,
      author_handle: author.handle || statusHandle,
      author_profile_url: profileUrl,
      tweet_text: tweetText,
      tweet_created_at: timeEl ? (timeEl.getAttribute("datetime") || timeEl.dateTime || "") : "",
      bookmark_collected_at: new Date().toISOString(),
      bookmark_source: "browser_dom_console",
      media_type: mediaType(article, hrefs, rawText),
      media_items: mediaItems(article),
      outbound_urls: Array.from(new Set(outbound)),
      quoted_tweet_url: quoted,
      quoted_tweet_text: quotedTweetText,
      quoted_author_handle: "",
      quoted_author_display_name: "",
      reply_to_url: "",
      is_thread_candidate: /show this thread|thread\b|^\s*1\//i.test(rawText) || /\b\d+\//.test(tweetText),
      language: "",
      raw_json_path: "",
      raw_html_path: "",
      extraction_confidence: tweetText ? "medium" : "low",
      extraction_notes: "Extracted from rendered X Bookmarks DOM in DevTools console; no local network request was made.",
      availability: "unknown",
      raw_text: rawText,
      raw_html: cfg.includeHtml ? article.outerHTML : "",
      raw_links: anchors,
      user_block: userBlock
    };
  }

  function collectVisible() {
    let added = 0;
    for (const article of Array.from(document.querySelectorAll('article[data-testid="tweet"]'))) {
      const record = extractArticle(article);
      if (!record?.tweet_id) continue;
      if (!seen.has(record.tweet_id)) added += 1;
      seen.set(record.tweet_id, record);
    }
    return added;
  }

  let idleScrolls = 0;
  let lastCount = 0;
  for (let i = 0; i < cfg.maxScrolls && seen.size < cfg.target; i += 1) {
    collectVisible();
    if (seen.size === lastCount) idleScrolls += 1;
    else idleScrolls = 0;
    if (idleScrolls >= 6) break;
    lastCount = seen.size;
    window.scrollBy(0, Math.max(600, window.innerHeight * 0.85));
    await sleep(cfg.delayMs);
  }
  collectVisible();

  const payload = {
    source: "browser_dom_console",
    page_url: location.href,
    title: document.title,
    run_started_at: runStartedAt,
    collected_at: new Date().toISOString(),
    target: cfg.target,
    max_scrolls: cfg.maxScrolls,
    delay_ms: cfg.delayMs,
    include_html: cfg.includeHtml,
    count: seen.size,
    records: Array.from(seen.values())
  };
  const json = JSON.stringify(payload, null, 2);
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  const filename = `x_bookmarks_console_${stamp}_${String(payload.count).padStart(5, "0")}.json`;

  window.__xBookmarkPayload = payload;
  window.__xBookmarkJson = json;
  window.__xBookmarkFilename = filename;
  if (typeof copy === "function") {
    copy(json);
    console.info(`Copied ${payload.count} raw bookmark records to clipboard as ${filename}.`);
  }
  try {
    const blob = new Blob([json], { type: "application/json" });
    const anchor = document.createElement("a");
    anchor.href = URL.createObjectURL(blob);
    anchor.download = filename;
    anchor.rel = "noopener";
    document.body.appendChild(anchor);
    anchor.click();
    setTimeout(() => {
      URL.revokeObjectURL(anchor.href);
      anchor.remove();
    }, 1000);
    console.info(`Triggered raw JSON download: ${filename}`);
  } catch (error) {
    console.warn("Download fallback failed.", error);
  }
  console.info("Raw bookmark payload is also available as window.__xBookmarkPayload", payload);
  alert(`X bookmark extraction saved ${payload.count} records as ${filename}.`);
})();
