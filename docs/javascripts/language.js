// Direct lesson URLs (including old bookmarks and anchors) are authoritative.
// Only the unqualified site entrance needs a remembered choice. Each language
// already has ordinary links for navigation, including with scripts disabled.
(() => {
  const key = "xpplab.docs.language";
  // Keep the selected study, shared recording or course exercise. A recording
  // with no translated summary may exist in only one library.
  function updateCounterpart(link) {
    if (!link?.dataset.pair) return;
    const url = new URL(link.href);
    const lesson = new URLSearchParams(location.search).get("lesson");
    if (link.dataset.pair === "lab") {
      if (lesson && /^[a-z0-9_-]+$/.test(lesson)) url.searchParams.set("lesson", lesson);
      url.hash = location.hash === "#saddle" ? location.hash : "";
    }
    if (link.dataset.pair === "library") {
      const pairedVideo = document.getElementById(location.hash.slice(1))?.matches(".xl-video[data-paired]");
      url.hash = pairedVideo || /^#study-[a-z][a-z0-9-]*$/.test(location.hash) ? location.hash : "";
    }
    if (link.dataset.pair === "document") {
      // Only carry fragments whose targets occur in both articles.
      const ids = link.dataset.unpaired ? JSON.parse(link.dataset.unpaired) : [];
      let id = "";
      try { id = decodeURIComponent(location.hash.slice(1)); } catch { /* malformed URL */ }
      url.hash = id && !ids.includes(id) && document.getElementById(id) ? location.hash : "";
    }
    if (link.dataset.pair === "course") {
      url.hash = /^#part-[1-9][0-9]*$/.test(location.hash) ? location.hash : "";
    }
    if (url.href !== link.href) link.href = url.href;
  }
  const refresh = () => updateCounterpart(document.querySelector(".xl-language a[data-pair]"));
  // Material treats alternate links as separate site roots and fetches
  // a sitemap from each. Ours are translations of one page. Exclude only
  // those links from the theme's document-ready scan and restore them as
  // the same event bubbles to the window. Static HTML stays self-contained.
  const translations = [...document.head.querySelectorAll('link[rel="alternate"][hreflang]')];
  document.addEventListener("DOMContentLoaded", () => {
    for (const link of translations) link.removeAttribute("rel");
    refresh();
  }, { capture: true, once: true });
  window.addEventListener("DOMContentLoaded", () => {
    for (const link of translations) link.rel = "alternate";
  }, { once: true });
  window.addEventListener("hashchange", refresh);
  document.addEventListener("xpplab:lesson", refresh);
  // Install before the selector is parsed. The next page may be followed
  // while a large lesson is still loading scripts or rendering mathematics.
  document.addEventListener("click", event => {
    const link = event.target.closest?.(".xl-language a[hreflang]");
    if (link) {
      // The target may be visible before deferred scripts and MathJax finish.
      updateCounterpart(link);
      try { localStorage.setItem(key, link.hreflang); } catch { /* Private browsing. */ }
    }
  }, true);
  const spanish = document.currentScript.dataset.spanishEntry;
  if (spanish && !location.search && !location.hash) {
    try {
      if (localStorage.getItem(key) === "es") location.replace(spanish);
    } catch { /* Storage is optional. */ }
  }
})();
