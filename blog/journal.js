const menu = document.querySelector("#hamburger");
const nav = document.querySelector("#nav");
function setMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute("aria-label", open ? "收起导航" : "展开导航");
}
menu.addEventListener("click", () => setMenu(!nav.classList.contains("open")));
document.addEventListener("click", event => {
  if (!event.target.closest(".menu")) setMenu(false);
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape") setMenu(false);
});

const filters = document.querySelectorAll("[data-filter]");
function filterBy(track) {
  if (![...filters].some(button => button.dataset.filter === track)) track = "";
  for (const button of filters) {
    button.setAttribute("aria-pressed", String(button.dataset.filter === track));
  }
  for (const row of document.querySelectorAll(".row")) {
    row.hidden = Boolean(track && row.dataset.track !== track);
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
let index;
function showMatches() {
  if (!index) return;
  const terms = input.value.toLowerCase().trim().split(/\s+/);
  matches.replaceChildren();
  for (const entry of index) {
    const text = [entry.title, entry.author, entry.summary, entry.track, entry.kind].join(" ").toLowerCase();
    if (!terms.every(term => text.includes(term))) continue;
    const link = document.createElement("a");
    link.href = root + entry.url;
    const detail = document.createElement("small");
    detail.textContent = entry.kind + " · " + entry.author;
    link.append(entry.title, detail);
    matches.append(link);
  }
  if (!matches.childElementCount) matches.textContent = "没有匹配的记录，试试作者姓名或研究方向。";
}
document.querySelector("#find").addEventListener("click", async () => {
  setMenu(false);
  dialog.showModal();
  input.focus();
  if (!index) {
    matches.textContent = "正在读取目录…";
    try {
      const response = await fetch(root + "search.json");
      index = await response.json();
    } catch {
      matches.textContent = "目录加载失败，请稍后重新打开搜索。";
      return;
    }
  }
  showMatches();
});
input.addEventListener("input", showMatches);
dialog.querySelector("form").addEventListener("submit", event => {
  if (document.activeElement === input) {
    event.preventDefault();
    matches.querySelector("a")?.click();
  }
});
dialog.addEventListener("click", event => {
  if (event.target === dialog && !dialog.matches(":hover")) dialog.close();
});
if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add("enter");
        observer.unobserve(entry.target);
      }
    }
  });
  document.querySelectorAll(".reveal").forEach(node => observer.observe(node));
}
