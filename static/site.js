const paths = {
  search: '<circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 5 5"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  user: '<circle cx="12" cy="8" r="3.5"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',
  calendar:
    '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v5m10-5v5M3 11h18"/>',
  pin: '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2"/>',
  graduation:
    '<path d="m2 9 10-5 10 5-10 5L2 9Zm4 3v5c3.5 3 8.5 3 12 0v-5m4-3v7"/>',
  briefcase:
    '<rect x="3" y="7" width="18" height="14" rx="3"/><path d="M8 7V5a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M3 12c4 3 14 3 18 0m-10 1h2v3h-2z"/>',
  cpu: '<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
  fingerprint:
    '<path d="M3 13a9 9 0 0 1 18 0m-15 2v-2a6 6 0 0 1 12 0c0 3-.2 5-1 7M9 19c1-2 0-4 0-6a3 3 0 0 1 6 0c0 4 0 6-2 9m-1-9c0 3 0 5-1 8M4 17l-1 2"/>',
  compass:
    '<circle cx="12" cy="12" r="9"/><path d="m16 8-2.5 5.5L8 16l2.5-5.5L16 8Z"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
};
document.querySelectorAll("[data-icon]").forEach((node) => {
  const shape = paths[node.dataset.icon];
  if (shape)
    node.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      shape +
      "</svg>";
});
const modal = document.querySelector("#searchbox");
document.querySelector(".search-trigger").addEventListener("click", () => {
  modal.showModal();
  modal.querySelector("input").focus();
});
document
  .querySelector(".close-dialog")
  .addEventListener("click", () => modal.close());
modal.addEventListener("click", (e) => {
  if (e.target === modal) modal.close();
});
document.querySelector(".hamburger").addEventListener("click", (e) => {
  const open = document.querySelector("#nav").classList.toggle("open");
  e.currentTarget.setAttribute("aria-expanded", String(open));
});
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-confirm]");
  if (b && !confirm(b.dataset.confirm)) e.preventDefault();
});
