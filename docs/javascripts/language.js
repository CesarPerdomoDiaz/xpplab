// Direct lesson URLs (including old bookmarks and anchors) are authoritative.
// Only the unqualified site entrance needs a remembered choice. Each language
// already has ordinary links for navigation, including with scripts disabled.
(() => {
  const key = "xpplab.docs.language";
  // Shared anchors identify studies in both libraries. A recording may only
  // exist in one language, so never carry its video ID across the switch.
  const lesson = new URLSearchParams(location.search).get("lesson");
  let fragment = location.hash;
  function updateCounterpart(link) {
    if (!link?.dataset.pair) return;
    const url = new URL(link.href);
    if (link.dataset.pair === "lab" && lesson && /^[a-z0-9_-]+$/.test(lesson)) {
      url.searchParams.set("lesson", lesson);
    }
    if (link.dataset.pair === "library") {
      url.hash = /^#study-[a-z][a-z0-9-]*$/.test(fragment) ? fragment : "";
    }
    if (url.href !== link.href) link.href = url.href;
  }
  const refresh = () => updateCounterpart(document.querySelector(".xl-language a[data-pair]"));
  document.addEventListener("DOMContentLoaded", refresh);
  window.addEventListener("hashchange", () => {
    fragment = location.hash;
    refresh();
  });
  // Install before the selector is parsed. The next page may be followed
  // while a large lesson is still loading scripts or rendering mathematics.
  document.addEventListener("click", event => {
    const link = event.target.closest?.(".xl-language a[hreflang]");
    if (link) {
      // The target may be visible before deferred scripts and MathJax finish.
      updateCounterpart(link);
      try { localStorage.setItem(key, link.hreflang); } catch { /* Private browsing. */ }
      // Navigate to the resolved address for a lesson or study. Leave
      // modified clicks, context menus and new tabs to the browser.
      if (link.dataset.pair && (link.hash || link.search) && event.button === 0 &&
          !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey &&
          !event.defaultPrevented && !link.target) {
        event.preventDefault();
        location.assign(link.href);
      }
    }
  }, true);
  const spanish = document.currentScript.dataset.spanishEntry;
  if (spanish && !location.search && !location.hash) {
    try {
      if (localStorage.getItem(key) === "es") location.replace(spanish);
    } catch { /* Storage is optional. */ }
  }
})();
