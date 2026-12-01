(() => {
  const stage = document.querySelector(".stage");
  const motion = stage.querySelector(".garden-motion");
  const toggle = stage.querySelector(".motion-toggle");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const narrow = matchMedia("(max-width:650px)");
  let requested = !reduced.matches && !navigator.connection?.saveData;
  let onScreen = false;

  function updateLabel() {
    toggle.setAttribute("aria-pressed", String(!requested));
    toggle.setAttribute("aria-label", requested ? "暂停背景动效" : "播放背景动效");
  }

  function sync() {
    updateLabel();
    if (!requested || !onScreen || document.hidden) {
      motion.pause();
      return;
    }
    const source = narrow.matches ? motion.dataset.mobile : motion.dataset.desktop;
    if (motion.getAttribute("src") !== source) {
      motion.classList.remove("playing");
      motion.src = source;
    }
    motion.play().catch(error => {
      if (error.name === "NotAllowedError") { requested = false; updateLabel(); }
    });
  }
  motion.addEventListener("playing", () => motion.classList.add("playing"));
  motion.addEventListener("error", () => {
    motion.classList.remove("playing");
    toggle.hidden = true;
  });
  if (motion.canPlayType("video/mp4")) {
    toggle.hidden = false;
    toggle.addEventListener("click", () => { requested = !requested; sync(); });
    new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; sync(); }).observe(stage);
    narrow.addEventListener("change", sync);
    reduced.addEventListener("change", () => { requested = !reduced.matches; sync(); });
    document.addEventListener("visibilitychange", sync);
  }
})();
