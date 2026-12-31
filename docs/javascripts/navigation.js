// The Material theme supplies the page tree and tracks visible headings.
// Keep its links usable without scripts, including direct #fragment URLs.
(() => {
  const sidebar = document.querySelector(".md-sidebar--primary");
  if (!sidebar) return;
  const es = document.documentElement.lang === "es";
  const top = document.querySelector(".md-top");
  if (top) {
    top.title = top.textContent.trim();
    top.setAttribute("aria-label", top.title);
    document.querySelector(".md-header__title")?.after(top);
  }
  const current = sidebar.querySelector("a.md-nav__link--active:not([href^='#'])");
  current?.setAttribute("aria-current", "page");
  const large = matchMedia("(min-width: 76.25em)");
  const outline = sidebar.querySelector(".md-nav--secondary");
  const drawer = document.getElementById("__drawer");
  const trigger = document.querySelector(".md-header label[for=__drawer]");
  const outlineTrigger = sidebar.querySelector(".md-nav__link[for=__toc]");
  let section;

  // Scroll the menu alone. Never move a keyboard user's focus while reading.
  function reveal(link) {
    if (!link?.getClientRects().length) return;
    const pane = large.matches ? sidebar.querySelector(".md-sidebar__scrollwrap")
      : link.closest(".md-nav__list[data-md-scrollfix]");
    if (!pane || pane.contains(document.activeElement)) return;
    const item = link.getBoundingClientRect();
    const box = pane.getBoundingClientRect();
    const inset = large.matches ? 50 + (current?.offsetHeight ?? 0) : 0;
    if (item.top < box.top + inset || item.bottom > box.bottom - 12) {
      pane.scrollTop += item.top - box.top - (box.height - item.height) / 2;
    }
  }

  if (outline) {
    const title = es ? "En esta página" : "On this page";
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "xl-outline-toggle";
    toggle.textContent = title;
    outline.id = "xl-outline";
    toggle.setAttribute("aria-controls", outline.id);
    toggle.setAttribute("aria-expanded", "true");
    toggle.addEventListener("click", () => {
      toggle.setAttribute("aria-expanded", String(toggle.getAttribute("aria-expanded") !== "true"));
    });
    outline.before(toggle);
    // Continue reading (and tabbing) at the chosen heading, even when
    // selecting it also closes the mobile drawer.
    outline.addEventListener("click", event => {
      const link = event.target.closest("a[href^='#']");
      if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const heading = document.getElementById(decodeURIComponent(link.hash.slice(1)));
      if (!heading) return;
      requestAnimationFrame(() => {
        if (!heading.hasAttribute("tabindex")) heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
      });
    });
    function track() {
      const active = outline.querySelector("a.md-nav__link--active");
      if (section === active) return;
      section?.removeAttribute("aria-current");
      section = active;
      section?.setAttribute("aria-current", "location");
      if (large.matches && toggle.getAttribute("aria-expanded") === "true")
        reveal(section);
    }
    new MutationObserver(track).observe(outline, {
      subtree: true, attributeFilter: ["class"],
    });
    track();
  }

  // On narrow layouts Material opens separate panels for the navigation,
  // the current group, and the headings. Its touch labels also need keyboard
  // activation and a way back from each panel.
  if (!drawer || !trigger) return;
  const toggles = [...sidebar.querySelectorAll("input.md-nav__toggle")];
  const controls = [trigger, ...sidebar.querySelectorAll("label[for]:not([for=__drawer])")];
  const menuName = es ? "Menú de navegación" : "Navigation menu";
  const back = es ? "Volver" : "Back";
  trigger.setAttribute("aria-label", menuName);
  for (const label of controls) {
    const isBack = label.classList.contains("md-nav__title");
    if (isBack) label.setAttribute("aria-label", back + " · " + label.textContent.trim());
    label.addEventListener("keydown", event => {
      if (large.matches || !["Enter", " "].includes(event.key)) return;
      event.preventDefault();
      event.stopPropagation();
      label.click();
    });
  }

  function adjust() {
    const small = !large.matches;
    sidebar.inert = small && !drawer.checked;
    if (outlineTrigger) {
      // Reopen at the current page. Otherwise Firefox can restore a
      // previously expanded headings panel on a new visit or resize.
      if (!drawer.checked) outlineTrigger.control.checked = false;
      if (small) outlineTrigger.setAttribute("aria-current", "page");
      else outlineTrigger.removeAttribute("aria-current");
    }
    for (const label of controls) {
      if (small) {
        label.tabIndex = 0;
        label.setAttribute("role", "button");
        if (!label.classList.contains("md-nav__title"))
          label.setAttribute("aria-expanded", String(label.control.checked));
      } else {
        label.removeAttribute("role");
        label.removeAttribute("aria-expanded");
        label.removeAttribute("tabindex");
      }
    }
    for (const checkbox of toggles) {
      const panel = checkbox.parentElement.querySelector(":scope > nav");
      if (panel) panel.inert = small && !checkbox.checked;
    }
    if (small && drawer.checked) {
      const onPage = outlineTrigger?.control.checked;
      const link = onPage ? section : outlineTrigger || current;
      if (link && !link.closest("[inert]")) reveal(link);
    }
  }
  function focusMenu(checkbox) {
    const active = sidebar.querySelectorAll("input.md-nav__toggle:checked ~ nav:not([inert], [inert] nav)");
    const panel = active[active.length - 1] ?? sidebar.querySelector(".md-nav--primary");
    const previous = !checkbox.checked && checkbox.parentElement.querySelector(":scope > label");
    const link = panel.querySelector(":scope > ul > .md-nav__item--active > .md-nav__link");
    const target = previous || (panel === outline && section) ||
      (link?.getClientRects().length && link) || panel.querySelector(".md-nav__title:not([for=__drawer]), a");
    target?.focus({ preventScroll: true });
  }
  for (const checkbox of [drawer, ...toggles]) {
    checkbox.addEventListener("change", () => {
      adjust();
      if (large.matches) return;
      if (drawer.checked) focusMenu(checkbox);
      else if (!document.activeElement?.closest("article")) trigger.focus({ preventScroll: true });
    });
  }
  sidebar.addEventListener("keydown", event => {
    if (!large.matches && event.key === "Escape" && drawer.checked) {
      event.preventDefault();
      event.stopPropagation();
      drawer.click();
    }
  });
  large.addEventListener("change", adjust);
  adjust();
})();
