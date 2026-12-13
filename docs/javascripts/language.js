// Direct lesson URLs (including old bookmarks and anchors) are authoritative.
// Only the unqualified site entrance needs a remembered choice. Each language
// already has ordinary links for navigation, including with scripts disabled.
(() => {
  const key = "xpplab.docs.language";
  // Shared anchors identify studies in both libraries. A recording may only
  // exist in one language, so never carry its video ID across the switch.
  const params = new URLSearchParams(location.search);
  const lesson = params.get("lesson");
  const study = params.get("study");
  const isStudy = hash => /^#study-[a-z][a-z0-9-]*$/.test(hash);
  let fragment = location.hash;
  // Ordinary links point directly to the shared anchor. On a language
  // change, carry the study key through the document request as well.
  // Resolve only an existing study on a paired catalogue, then leave a
  // clean bookmark. This works even if browser storage is disabled.
  if (study && isStudy("#study-" + study)) {
    document.addEventListener("DOMContentLoaded", () => {
      const id = "study-" + study;
      if (!document.querySelector('.xl-language a[data-pair="library"]') ||
          !document.getElementById(id) || (location.hash && location.hash !== "#" + id)) return;
      const clean = new URL(location.href);
      clean.searchParams.delete("study");
      clean.hash = "";
      history.replaceState(history.state, "", clean);
      fragment = "#" + id;
      location.replace(fragment);
    });
  }
  function updateCounterpart(link) {
    if (!link?.dataset.pair) return;
    const url = new URL(link.href);
    if (link.dataset.pair === "lab" && lesson && /^[a-z0-9_-]+$/.test(lesson)) {
      url.searchParams.set("lesson", lesson);
    }
    if (link.dataset.pair === "library") {
      url.hash = isStudy(fragment) ? fragment : "";
    }
    if (url.href !== link.href) link.href = url.href;
  }
  const refresh = () => updateCounterpart(document.querySelector(".xl-language a[data-pair]"));
  document.addEventListener("DOMContentLoaded", refresh);
  window.addEventListener("hashchange", () => {
    if (location.hash) fragment = location.hash;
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
        const destination = new URL(link.href);
        if (link.dataset.pair === "library" && isStudy(destination.hash))
          destination.searchParams.set("study", destination.hash.slice(7));
        location.assign(destination);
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
