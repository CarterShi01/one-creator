import { useCallback, useEffect, useMemo, useSyncExternalStore } from "react";
import { DOMAINS, NAV_KEYS, type DomainKey, type NavKey } from "./nav";

/**
 * The URL state layer, moving "what am I looking at" from component memory
 * into the address bar.
 *
 * Why this had to exist: the whole site used to have exactly one URL. The
 * consequence was not a missing feature but four things people do every
 * day becoming impossible — bookmarking a habit like "open the team health
 * check first thing Monday," sharing "look at this" with yourself on
 * another machine, surviving a refresh (the panel polls every couple of
 * minutes, so refreshing is routine, not exceptional), and, worst of all,
 * browser back meaning "leave the app entirely" — everywhere else on the
 * web, back means "return to the previous view," and here it meant "close
 * the cockpit." People stop clicking anything once they've been burned by that.
 *
 * Why not a router library: it was tried and removed, for two reasons,
 * neither a matter of taste. It solves problems this app does not have —
 * nested routes, loaders, a data API, code-splitting boundaries — none of
 * which are used here; what's actually needed is five views and a handful
 * of query params. And it measurably widened the attack surface of a
 * publicly exposed panel — a security audit at the time flagged over a
 * dozen advisories, with even the latest version still carrying one
 * unresolved CSRF advisory. Carrying an ongoing advisory stream for
 * capability that goes unused was not worth it; removing it brought the
 * audit to zero vulnerabilities.
 *
 * Why query params rather than paths: path-based routing requires the
 * server to fall back to the app shell for every unknown path, and this web
 * bundle is served by a static file server with no such fallback
 * configured — changing that deployment topology costs far more than it
 * buys, and a misconfiguration would 404 a path directly, defeating the
 * whole point of a deep link. Query params work on any static server as-is,
 * equally bookmarkable, shareable, and back/forward-navigable. Switching
 * can happen later once a fallback is confirmed in place.
 */

/** The view key's param name in the URL, kept short since it appears in
 every shared link. */
const VIEW_PARAM = "v";

const listeners = new Set<() => void>();

function emit(): void {
  for (const l of listeners) l();
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  // popstate only fires on back/forward, never on pushState/replaceState,
  // so those are emitted manually
  window.addEventListener("popstate", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("popstate", cb);
  };
}

function readSearch(): string {
  return window.location.search;
}

/**
 * Writes to the address bar.
 *
 * The push-vs-replace criterion is whether this step deserves its own
 * back-history entry: switching views or opening a drawer pushes, since
 * back should return to the previous view or close the drawer; changing a
 * filter or typing into a search box replaces, or typing eight characters
 * would take eight presses of back to undo.
 */
function write(next: URLSearchParams, replace: boolean): void {
  const qs = next.toString();
  const url = `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`;
  if (url === `${window.location.pathname}${window.location.search}${window.location.hash}`) return;
  if (replace) window.history.replaceState(null, "", url);
  else window.history.pushState(null, "", url);
  emit();
}

/** A read-only page of the current query; any component using it
 re-renders when the URL changes. */
export function useSearchParams(): URLSearchParams {
  const search = useSyncExternalStore(subscribe, readSearch, () => "");
  return useMemo(() => new URLSearchParams(search), [search]);
}

export interface ParamOptions {
  /** Removes a param from the URL when it equals its default — the address
  bar should not accumulate a pile of meaningless default values. */
  defaultValue?: string;
  replace?: boolean;
}

/**
 * One query param mirrored as one piece of UI state, shaped like useState
 * so replacing an existing useState call is a line-for-line change.
 */
export function useParam(
  key: string,
  { defaultValue = "", replace = true }: ParamOptions = {},
): [string, (value: string) => void] {
  const params = useSearchParams();
  const value = params.get(key) ?? defaultValue;

  const set = useCallback(
    (next: string) => {
      const p = new URLSearchParams(window.location.search);
      if (!next || next === defaultValue) p.delete(key);
      else p.set(key, next);
      write(p, replace);
    },
    [key, defaultValue, replace],
  );

  return [value, set];
}

/**
 * Used when one interaction needs to change multiple params at once (for
 * example, switching a lens while clearing a stale selection). Calling set
 * separately for each would write two history entries, and pressing back
 * once would only roll back half the change.
 */
export function useParamBatch(): (
  patch: Record<string, string | null>,
  opts?: { replace?: boolean },
) => void {
  return useCallback((patch, opts) => {
    const p = new URLSearchParams(window.location.search);
    for (const [k, v] of Object.entries(patch)) {
      if (v == null || v === "") p.delete(k);
      else p.set(k, v);
    }
    write(p, opts?.replace ?? true);
  }, []);
}

function isNavKey(v: string): v is NavKey {
  return (NAV_KEYS as readonly string[]).includes(v);
}

export function navigateToView(key: NavKey): void {
  const params = new URLSearchParams();
  if (key !== "home") params.set(VIEW_PARAM, key);
  write(params, false);
}

export function navigateWithParams(patch: Record<string, string | null>): void {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(patch)) {
    if (value != null && value !== "" && !(key === VIEW_PARAM && value === "home")) params.set(key, value);
  }
  write(params, false);
}

/** A real href for a route descriptor, used by internal anchors so copy-link,
 open-in-new-tab and the status bar all retain normal browser semantics. */
export function hrefWithParams(patch: Record<string, string | null>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(patch)) {
    if (value != null && value !== "" && !(key === VIEW_PARAM && value === "home")) params.set(key, value);
  }
  const query = params.toString();
  return `${window.location.pathname}${query ? `?${query}` : ""}`;
}

export function patchCurrentParams(patch: Record<string, string | null>, replace = true): void {
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(patch)) {
    if (value == null || value === "") params.delete(key);
    else params.set(key, value);
  }
  write(params, replace);
}

/**
 * The current view. Switching views pushes (back returns to the previous
 * view) and drops every param from the previous view — a search term meant
 * for the infra table would only produce a confusingly empty table if
 * carried into the team portal.
 */
export function useView(): [NavKey, (key: NavKey) => void] {
  const params = useSearchParams();
  const raw = params.get(VIEW_PARAM) ?? "home";
  // Stable migration for routes that were folded into a parent surface.
  // Old bookmarks stay valid, while all new navigation emits only the
  // canonical parent route plus a sub-view parameter.
  const migrated = raw === "act" || raw === "cron" ? "assistant"
    : raw === "runtime" || raw === "runtime-center" ? "workbench"
      : raw === "desk" || raw === "storage" ? "onboarding"
        : raw === "notebook" ? "memory"
          : raw;
  const view: NavKey = isNavKey(migrated) ? migrated : "home";
  useEffect(() => {
    if (!["act", "cron", "runtime", "runtime-center", "desk", "storage", "notebook"].includes(raw)) return;
    const next = new URLSearchParams(window.location.search);
    if (raw === "act" || raw === "cron") {
      next.set(VIEW_PARAM, "assistant");
      next.set("assistant", raw === "cron" ? "automation" : "chat");
    } else if (raw === "runtime" || raw === "runtime-center") {
      next.set(VIEW_PARAM, "workbench");
      next.set("workbench", raw === "runtime" ? "execution" : "center");
    } else if (raw === "desk" || raw === "storage") {
      next.set(VIEW_PARAM, "onboarding");
      next.set("system", raw === "desk" ? "files" : "health");
    } else {
      next.set(VIEW_PARAM, "memory");
      next.set("knowledge", "notebook");
    }
    write(next, true);
  }, [raw]);

  const setView = useCallback((key: NavKey) => {
    navigateToView(key);
  }, []);

  return [view, setView];
}

/** The map's four context indices. Writing one replaces the previous
 view's params wholesale, never carrying an old filter into a new index. */
export function useMapView(): [DomainKey, (key: DomainKey) => void] {
  const params = useSearchParams();
  const raw = params.get("kind") ?? "goals";
  const kind = DOMAINS.some((domain) => domain.key === raw) ? (raw as DomainKey) : "goals";

  const setMapView = useCallback((next: DomainKey) => {
    const p = new URLSearchParams();
    p.set(VIEW_PARAM, "map");
    p.set("kind", next);
    write(p, false);
  }, []);

  return [kind, setMapView];
}
