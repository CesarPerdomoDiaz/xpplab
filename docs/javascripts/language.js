// Direct lesson URLs (including old bookmarks and anchors) are authoritative.
// Only the unqualified site entrance needs a remembered choice. Each language
// already has ordinary links for navigation, including with scripts disabled.
(() => {
  const key = "xpplab.docs.language";
  // Shared anchors identify studies in both libraries. A recording may only
  // exist in one language, so never carry its video ID across the switch.
  function updateCounterpart(link = document.querySelector(".xl-language > a[hreflang]")) {
    if (!link) return;
    if (document.getElementById("xpplab-browser")) {
      const lesson = new URLSearchParams(location.search).get("lesson");
      if (lesson && /^[a-z0-9_-]+$/.test(lesson)) link.search = "?lesson=" + lesson;
    }
    if (/^#study-[a-z][a-z0-9-]*$/.test(location.hash) &&
        document.querySelector(".xl-studies " + location.hash)) {
      link.hash = location.hash;
    } else if (link.hash) {
      link.hash = "";
    }
  }
  document.addEventListener("DOMContentLoaded", () => updateCounterpart());
  window.addEventListener("hashchange", () => updateCounterpart());
  // Install before the selector is parsed. The next page may be followed
  // while a large lesson is still loading scripts or rendering mathematics.
  document.addEventListener("click", event => {
    const link = event.target.closest?.(".xl-language a[hreflang]");
    if (link) {
      // The target may be visible before deferred scripts and MathJax finish.
      if (link.matches(".xl-language > a")) updateCounterpart(link);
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
