import { useCallback, useSyncExternalStore } from "react";
import { getLanguage, onLanguageChange, type Language } from "../src/i18n.js";

/** `t("English", "中文")` for the language the person chose; re-renders when they switch. */
export function useT(): { readonly language: Language; readonly t: (en: string, zh: string) => string } {
  const language = useSyncExternalStore(onLanguageChange, getLanguage);
  const t = useCallback((en: string, zh: string) => (language === "zh" ? zh : en), [language]);
  return { language, t };
}
