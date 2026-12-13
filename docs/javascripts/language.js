// Direct lesson URLs (including old bookmarks and anchors) are authoritative.
// Only the unqualified site entrance needs a remembered choice. Each language
// already has ordinary links for navigation, including with scripts disabled.
(() => {
  const selector = document.querySelector(".xl-language");
  if (!selector) return;
  const key = "xpplab.docs.language";
  selector.addEventListener("click", event => {
    const link = event.target.closest("a[hreflang]");
    if (link) {
      try { localStorage.setItem(key, link.hreflang); } catch { /* Private browsing. */ }
    }
  });
  const spanish = selector.querySelector(':scope > a[hreflang="es"]');
  if (spanish && selector.hasAttribute("data-entry") && !location.search && !location.hash) {
    try {
      if (localStorage.getItem(key) === "es") location.replace(spanish.href);
    } catch { /* Storage is optional. */ }
  }
})();
