// Language choice for the whole website: the person's saved choice, otherwise the
// browser language. It never uses a query parameter, because the edge gives
// some query keys on "/" to the application.
const KEY = "oc.lang";
const listeners = new Set();

function saved() {
  try {
    const value = localStorage.getItem(KEY);
    return value === "en" || value === "zh" ? value : null;
  } catch {
    return null;
  }
}

export function preferredLanguage(languages = navigator.languages?.length ? navigator.languages : [navigator.language]) {
  for (const language of languages) {
    if (/^zh\b/i.test(language || "")) return "zh";
    if (/^en\b/i.test(language || "")) return "en";
  }
  return "en";
}

export function getLanguage() {
  return document.documentElement.lang.startsWith("zh") ? "zh" : "en";
}

function apply(language) {
  const root = document.documentElement;
  root.lang = language === "zh" ? "zh-CN" : "en";
  const title = root.dataset[language === "zh" ? "titleZh" : "titleEn"];
  if (title) document.title = title;
  for (const listener of listeners) listener(language);
}

export function setLanguage(language) {
  try { localStorage.setItem(KEY, language); } catch { /* the choice still applies to this page */ }
  apply(language);
}

export function onLanguageChange(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Apply the language and wire every toggle on the page. Call once, as early as possible. */
export function startLanguage(root = document) {
  document.documentElement.dataset.titleEn ??= document.title;
  apply(saved() ?? preferredLanguage());
  root.addEventListener("click", (event) => {
    if (event.target instanceof Element && event.target.closest("[data-lang-toggle]")) {
      setLanguage(getLanguage() === "zh" ? "en" : "zh");
    }
  });
}

/** The page stays hidden until the language is known, so nobody sees it switch. */
export function reveal() {
  document.documentElement.dataset.ready = "";
}
