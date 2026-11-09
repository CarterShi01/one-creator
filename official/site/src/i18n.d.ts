export type Language = "en" | "zh";
export function preferredLanguage(languages?: readonly string[]): Language;
export function getLanguage(): Language;
export function setLanguage(language: Language): void;
export function onLanguageChange(listener: (language: Language) => void): () => void;
export function startLanguage(root?: Document): void;
export function reveal(): void;
