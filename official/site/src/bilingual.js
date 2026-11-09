// Every visible string exists in English and Chinese. Both are in the document;
// the stylesheet shows the one that matches <html lang>. Without JavaScript the
// page is complete in English.
const escapes = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => escapes[character]);
}

/** One phrase in both languages. Arguments are trusted HTML written in this repository. */
export function bi(en, zh) {
  return `<span lang="en">${en}</span><span lang="zh">${zh}</span>`;
}

/** Expand the page-template shorthand {{English||中文}} into both languages. */
export function expandBilingual(html) {
  const expanded = html.replace(/\{\{([\s\S]*?)\|\|([\s\S]*?)\}\}/g, (_match, en, zh) => bi(en.trim(), zh.trim()));
  if (/\{\{|\}\}/.test(expanded)) throw new Error("Unbalanced bilingual shorthand in a website page");
  return expanded;
}
