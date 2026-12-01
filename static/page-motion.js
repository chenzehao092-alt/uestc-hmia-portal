(() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const root = document.documentElement;
  const isCatalog = path => ["/", "/activities/", "/projects/", "/search/"].includes(path);
  const entryId = path => /^\/entry\/(\d+)\/$/.exec(path)?.[1];
  const isPublic = path => isCatalog(path) || path === "/about/" || !!entryId(path);

  // Both documents name only the cover being opened or returned to.
  function prepare(transition, activation) {
    if (!transition) return;
    if (reduced.matches || !activation?.from?.url || !activation?.entry?.url) {
      transition.skipTransition();
      return;
    }
    const from = new URL(activation.from.url);
    const to = new URL(activation.entry.url);
    if (from.pathname === to.pathname || from.origin !== to.origin) {
      transition.skipTransition();
      return;
    }
    let cover;
    let kind = isPublic(from.pathname) && isPublic(to.pathname) ? "section" : "quiet";
    const opening = isCatalog(from.pathname) && entryId(to.pathname);
    const closing = entryId(from.pathname) && isCatalog(to.pathname);
    if (opening || closing) {
      cover = document.querySelector('[data-entry-cover="' + (opening || entryId(from.pathname)) + '"]');
      if (cover) {
        const bounds = cover.getBoundingClientRect();
        if (bounds.bottom > 0 && bounds.top < innerHeight) {
          cover.style.viewTransitionName = "story-cover";
          kind = opening ? "open" : "return";
        }
      }
    }
    root.dataset.pageTurn = kind;
    function clear() {
      if (cover) cover.style.removeProperty("view-transition-name");
      delete root.dataset.pageTurn;
    }
    transition.finished.then(clear, clear);
  }

  window.addEventListener("pageswap", event => prepare(event.viewTransition, event.activation));
  window.addEventListener("pagereveal", event => prepare(event.viewTransition, window.navigation?.activation));

  // A short entrance for browsers without cross-document transitions.
  if (!("onpagereveal" in window) && !reduced.matches &&
      performance.getEntriesByType("navigation")[0]?.type === "navigate" && document.referrer) {
    const previous = new URL(document.referrer);
    if (previous.origin === location.origin && previous.pathname !== location.pathname) {
      (document.querySelector("#main > .inner, #main > .access-layout, #content") ||
        document.querySelector("main"))?.classList.add("page-arrival");
    }
  }

  const sections = document.querySelectorAll(".exhibit-title, .study, .journal-head, .homecards .entrycard, .calendar, .join-scene");
  if (sections.length && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
      for (const {target, isIntersecting} of entries) {
        if (!isIntersecting) continue;
        if (!reduced.matches) target.classList.add("chapter-in");
        observer.unobserve(target);
      }
    }, {threshold:.08});
    sections.forEach(section => observer.observe(section));
  }
})();
