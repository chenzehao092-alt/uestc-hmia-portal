const menu = document.querySelector("#hamburger");
const nav = document.querySelector("#nav");

function setMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute("aria-label", open ? "收起导航" : "展开导航");
}

menu.addEventListener("click", () => setMenu(!nav.classList.contains("open")));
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
