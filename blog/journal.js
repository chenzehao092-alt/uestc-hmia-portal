const menu = document.querySelector("#hamburger");
const nav = document.querySelector("#nav");

function setMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute("aria-label", open ? "收起导航" : "展开导航");
}

menu.addEventListener("click", () => {
  const open = !nav.classList.contains("open");
  setMenu(open);
  if (open) nav.querySelector("a").focus({preventScroll: true});
});
document.addEventListener("focusin", event => {
  if (!event.target.closest(".mast")) setMenu(false);
});
document.addEventListener("click", event => {
  if (!event.target.closest(".mast")) setMenu(false);
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && nav.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});

const filters = [...document.querySelectorAll("[data-filter]")];

function filterBy(track) {
  const active = filters.some(button => button.dataset.filter === track) ? track : "";
  for (const button of filters) {
    button.setAttribute("aria-pressed", String(button.dataset.filter === active));
  }
  for (const row of document.querySelectorAll("[data-track]")) {
    row.hidden = Boolean(active && row.dataset.track !== active);
  }
}

if (filters.length) {
  filterBy(new URL(location.href).searchParams.get("track"));
  for (const button of filters) {
    button.addEventListener("click", () => {
      const url = new URL(location.href);
      const track = button.dataset.filter;
      if (track) url.searchParams.set("track", track);
      else url.searchParams.delete("track");
      history.replaceState(null, "", url);
      filterBy(track);
    });
  }
}

const root = document.body.dataset.root;
const dialog = document.querySelector("#search");
const input = document.querySelector("#query");
const matches = document.querySelector("#matches");
const find = document.querySelector("#find");
let index;

function showMatches() {
  if (!index) return;
  const terms = input.value.toLowerCase().trim().split(/\s+/);
  matches.replaceChildren();
  for (const entry of index) {
    const searchable = [entry.title, entry.author, entry.summary, entry.track, entry.kind];
    const text = searchable.join(" ").toLowerCase();
    if (!terms.every(term => text.includes(term))) continue;

    const result = document.createElement(entry.url ? "a" : "div");
    result.className = "search-result";
    if (entry.url) result.href = root + entry.url;
    const detail = document.createElement("small");
    detail.textContent = entry.url ? [entry.kind, entry.author].join(" · ") : entry.summary;
    result.append(entry.title, detail);
    matches.append(result);
  }
  if (!matches.childElementCount) matches.textContent = "没有匹配的记录，请试试其他关键词。";
}

find.addEventListener("click", async () => {
  setMenu(false);
  dialog.showModal();
  input.focus();
  if (!index) {
    matches.textContent = "正在读取目录…";
    try {
      const response = await fetch(document.body.dataset.searchUrl);
      if (!response.ok) throw new Error("Unable to load the search index");
      index = await response.json();
    } catch {
      matches.textContent = "目录加载失败，请关闭后重新打开搜索。";
      return;
    }
  }
  showMatches();
});
input.addEventListener("input", showMatches);
dialog.querySelector(".search-form").addEventListener("submit", event => {
  event.preventDefault();
  const first = matches.firstElementChild;
  if (first?.matches("a")) first.click();
});
dialog.addEventListener("close", () => find.focus());
dialog.addEventListener("click", event => {
  if (event.target === dialog) dialog.close();
});

// Trace the same wave family used in the cortical illustration.
function signalMotion(canvas) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const button = document.querySelector("#motion");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let visible = false;
  let paused = false;
  let frame, previous = 0, elapsed = 0;

  function draw(now) {
    frame = requestAnimationFrame(draw);
    if (now - previous < 32) return;
    elapsed += Math.min(now - previous, 60) / 1000;
    previous = now;
    ctx.clearRect(0, 0, 1500, 900);
    ctx.globalCompositeOperation = "lighter";
    for (let i = 0; i < 58; i++) {
      const t = i / 58;
      const phase = (elapsed * (.075 + .012 * (i % 5)) + i * .618) % 1;
      const x = phase * 1060 - 620;
      const y = 162 + Math.sin(x / 146 + 2 * t) * 89
        + Math.sin(x / 85 + 3 * t) * 28 + 89 * t - x * .36;
      const size = i % 6 ? 1.1 : 2.2;
      ctx.globalAlpha = Math.min(1, phase * 4, (1 - phase) * 8)
        * Math.max(0, Math.min(1, (445 - y) / 125));
      ctx.fillStyle = "#bde8ff";
      ctx.beginPath();
      ctx.arc(1060 + x, 438 + y, size, 0, Math.PI * 2);
      ctx.fill();
      if (size > 2) {
        const glow = ctx.createRadialGradient(1060+x,438+y,0,1060+x,438+y,14);
        glow.addColorStop(0, "#4eb8ffb0");
        glow.addColorStop(1, "transparent");
        ctx.fillStyle = glow;
        ctx.fillRect(1046+x,424+y,28,28);
      }
    }
  }
  function sync() {
    cancelAnimationFrame(frame);
    if (visible && !paused && !reduced.matches && !document.hidden) {
      frame = requestAnimationFrame(draw);
    }
  }
  button.hidden = false;
  button.addEventListener("click", () => {
    paused = !paused;
    button.setAttribute("aria-label", paused ? "播放背景动画" : "暂停背景动画");
    button.querySelector("path").setAttribute("d", paused ? "M7 5l11 7-11 7Z" : "M9 6v12M15 6v12");
    sync();
  });
  reduced.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  }).observe(canvas);
}

const signalCanvas = document.querySelector(".hero-art canvas");
if (signalCanvas) signalMotion(signalCanvas);
