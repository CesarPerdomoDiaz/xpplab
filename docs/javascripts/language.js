// Direct lesson URLs (including old bookmarks and anchors) are authoritative.
// Only the unqualified site entrance needs a remembered choice. Each language
// already has ordinary links for navigation, including with scripts disabled.
(() => {
  const key = "xpplab.docs.language";
  // Install before the selector is parsed. The next page may be followed
  // while a large lesson is still loading scripts or rendering mathematics.
  document.addEventListener("click", event => {
    const link = event.target.closest?.(".xl-language a[hreflang]");
    if (link) {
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
