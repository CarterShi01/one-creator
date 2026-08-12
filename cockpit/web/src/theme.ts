import { useCallback, useEffect, useState } from "react";

/**
 * Theme, three states: null means follow the system, plus light and dark.
 *
 * Theme used to be a bare piece of component state, lost on every
 * refresh — for a panel opened a dozen times a day, that meant it always
 * fell back to following the system, so the toggle only ever worked for
 * the current screen. That's a toy, not a setting.
 *
 * First-paint flash is handled by an inline script in the HTML shell,
 * which stamps the theme attribute before React even mounts; this module
 * only handles runtime reads/writes and cross-tab sync. Both places share
 * the same storage key, and renaming it means updating both.
 */
const KEY = "oc-cockpit:theme:v1";

export type Theme = "dark" | "light" | null;

function read(): Theme {
  try {
    const v = localStorage.getItem(KEY);
    return v === "dark" || v === "light" ? v : null;
  } catch {
    return null;
  }
}

function systemTheme(): "dark" | "light" {
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function useTheme(): { theme: Theme; toggle: () => void; reset: () => void } {
  const [theme, setTheme] = useState<Theme>(read);

  useEffect(() => {
    const root = document.documentElement;
    if (theme) root.setAttribute("data-theme", theme);
    else root.removeAttribute("data-theme");

    try {
      if (theme) localStorage.setItem(KEY, theme);
      else localStorage.removeItem(KEY);
    } catch {
      /* private browsing: degrades to session-only persistence, never an error */
    }
  }, [theme]);

  // the same person with two tabs open should see a consistent theme, or
  // one of them would look broken
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === KEY) setTheme(read());
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const toggle = useCallback(() => {
    // while following the system, the first click must flip to the
    // opposite of the system theme, or it would look like nothing happened
    setTheme((t) => ((t ?? systemTheme()) === "light" ? "dark" : "light"));
  }, []);

  const reset = useCallback(() => setTheme(null), []);

  return { theme, toggle, reset };
}
