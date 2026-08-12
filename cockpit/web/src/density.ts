import { useCallback, useEffect, useState } from "react";

/**
 * Density toggle: comfortable versus compact.
 *
 * Why this is a real product capability rather than a preference toy: the
 * same cockpit gets viewed under two very different conditions — half a
 * screen on a small laptop, and full screen on a large external monitor. A
 * single fixed size is guaranteed to be wrong at one end: compact feels
 * cramped on a large screen, comfortable can't fit three rows on a small
 * one. Professional consoles all offer this switch, not for polish but
 * because screen size is not a constant.
 *
 * Implementation touches only the spacing tokens on the 4px grid, never
 * font size — font size is the floor for readability, and density should
 * never borrow space from it.
 */
const KEY = "oc-cockpit:density:v1";

export type Density = "comfortable" | "compact";

function read(): Density {
  try {
    return localStorage.getItem(KEY) === "compact" ? "compact" : "comfortable";
  } catch {
    return "comfortable";
  }
}

export function useDensity(): { density: Density; toggle: () => void } {
  const [density, setDensity] = useState<Density>(read);

  useEffect(() => {
    const root = document.documentElement;
    if (density === "compact") root.setAttribute("data-density", "compact");
    else root.removeAttribute("data-density");
    try {
      localStorage.setItem(KEY, density);
    } catch {
      /* private browsing: degrades to session-only persistence */
    }
  }, [density]);

  const toggle = useCallback(
    () => setDensity((d) => (d === "compact" ? "comfortable" : "compact")),
    [],
  );

  return { density, toggle };
}
