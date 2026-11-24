import { useSyncExternalStore } from "react";

/**
 * 外观: which palette this device shows (系统 › 设置 › 外观).
 *
 * Appearance belongs to the device, not to the signed-in person: the first-run
 * screen appears before anyone is signed in and must already wear the right
 * palette. It is stored in localStorage and applied as data-oc-theme on <html>;
 * tokens.css holds the values. Forced colours (Windows high contrast) override
 * everything through CSS and need nothing from here.
 */
export type ThemeId = "paper" | "cool" | "ink" | "abyss";
export type LightThemeId = "paper" | "cool";
export type DarkThemeId = "ink" | "abyss";

export interface Appearance {
  /** Follow the system's light or dark setting, using `light` and `dark`. */
  readonly followSystem: boolean;
  /** The palette when not following the system. */
  readonly theme: ThemeId;
  readonly light: LightThemeId;
  readonly dark: DarkThemeId;
}

export interface ThemeOption {
  readonly id: ThemeId;
  readonly label: string;
  readonly scheme: "light" | "dark";
}

export const THEMES: readonly ThemeOption[] = [
  { id: "paper", label: "暖白", scheme: "light" },
  { id: "cool", label: "冷灰", scheme: "light" },
  { id: "ink", label: "暖黑", scheme: "dark" },
  { id: "abyss", label: "深海", scheme: "dark" },
];

export const DEFAULT_APPEARANCE: Appearance = { followSystem: true, theme: "paper", light: "paper", dark: "ink" };
export const APPEARANCE_STORAGE_KEY = "oc.appearance.v1";

const LIGHT = new Set<string>(["paper", "cool"]);
const DARK = new Set<string>(["ink", "abyss"]);
const DARK_QUERY = "(prefers-color-scheme: dark)";

/** Anything unreadable falls back to the default, field by field. */
export function parseAppearance(raw: string | null | undefined): Appearance {
  if (!raw) return DEFAULT_APPEARANCE;
  let value: unknown;
  try { value = JSON.parse(raw); } catch { return DEFAULT_APPEARANCE; }
  if (!value || typeof value !== "object") return DEFAULT_APPEARANCE;
  const record = value as Record<string, unknown>;
  const theme = typeof record.theme === "string" && (LIGHT.has(record.theme) || DARK.has(record.theme)) ? record.theme as ThemeId : DEFAULT_APPEARANCE.theme;
  return {
    followSystem: typeof record.followSystem === "boolean" ? record.followSystem : DEFAULT_APPEARANCE.followSystem,
    theme,
    light: typeof record.light === "string" && LIGHT.has(record.light) ? record.light as LightThemeId : DEFAULT_APPEARANCE.light,
    dark: typeof record.dark === "string" && DARK.has(record.dark) ? record.dark as DarkThemeId : DEFAULT_APPEARANCE.dark,
  };
}

export function resolveTheme(appearance: Appearance, systemDark: boolean): ThemeId {
  if (!appearance.followSystem) return appearance.theme;
  return systemDark ? appearance.dark : appearance.light;
}

/**
 * Choosing a palette card. While following the system the card replaces the
 * light or dark choice of its own kind; otherwise it becomes the palette.
 */
export function chooseTheme(appearance: Appearance, id: ThemeId): Appearance {
  if (!appearance.followSystem) return { ...appearance, theme: id };
  return LIGHT.has(id) ? { ...appearance, light: id as LightThemeId } : { ...appearance, dark: id as DarkThemeId };
}

function storage(): Storage | null {
  try { return typeof window === "undefined" ? null : window.localStorage; } catch { return null; }
}

function systemDark(): boolean {
  try { return typeof window !== "undefined" && window.matchMedia(DARK_QUERY).matches; } catch { return false; }
}

let memory: Appearance | null = null;
let snapshot: { readonly appearance: Appearance; readonly theme: ThemeId } | null = null;
const listeners = new Set<() => void>();
const themeListeners = new Set<(theme: ThemeId) => void>();

export function readAppearance(): Appearance {
  if (memory) return memory;
  try { return parseAppearance(storage()?.getItem(APPEARANCE_STORAGE_KEY)); } catch { return DEFAULT_APPEARANCE; }
}

function apply(): void {
  const appearance = readAppearance();
  const theme = resolveTheme(appearance, systemDark());
  const changed = snapshot?.theme !== theme;
  snapshot = { appearance, theme };
  if (typeof document !== "undefined") document.documentElement.dataset.ocTheme = theme;
  for (const listener of listeners) listener();
  if (changed) for (const listener of themeListeners) listener(theme);
}

export function writeAppearance(next: Appearance): void {
  memory = next;
  try { storage()?.setItem(APPEARANCE_STORAGE_KEY, JSON.stringify(next)); memory = null; } catch { /* in memory only */ }
  apply();
}

/** The palette in effect right now. */
export function currentTheme(): ThemeId {
  return snapshot?.theme ?? resolveTheme(readAppearance(), systemDark());
}

/** Called once by each entry before React renders. Returns a cleanup. */
export function installAppearance(): () => void {
  apply();
  if (typeof window === "undefined") return () => {};
  const media = window.matchMedia?.(DARK_QUERY);
  const onSystem = () => apply();
  const onStorage = (event: StorageEvent) => { if (event.key === APPEARANCE_STORAGE_KEY) { memory = null; apply(); } };
  media?.addEventListener?.("change", onSystem);
  window.addEventListener("storage", onStorage);
  return () => { media?.removeEventListener?.("change", onSystem); window.removeEventListener("storage", onStorage); };
}

/** Notified when the palette in effect changes (for canvases that cannot read CSS variables live). */
export function observeTheme(listener: (theme: ThemeId) => void): () => void {
  themeListeners.add(listener);
  return () => { themeListeners.delete(listener); };
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function getSnapshot(): Appearance {
  if (!snapshot) snapshot = { appearance: readAppearance(), theme: resolveTheme(readAppearance(), systemDark()) };
  return snapshot.appearance;
}

export function useAppearance(): Appearance {
  return useSyncExternalStore(subscribe, getSnapshot, () => DEFAULT_APPEARANCE);
}

export function useCurrentTheme(): ThemeId {
  useAppearance();
  return currentTheme();
}
