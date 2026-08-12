import { useCallback, useMemo } from "react";
import { useParam } from "./url";

/**
 * Table sorting: a table in a console must not have only one order.
 *
 * The three tables (roster, catalog, capability atoms) used to have
 * hardcoded sort orders. Each default was reasonable, but a reasonable
 * default isn't a sole order: wanting to find one by name during
 * governance, wanting reds surfaced first while debugging, wanting to sort
 * by least reuse during an audit — none of those were possible.
 *
 * The sort key lives in the URL, so a view like "catalog sorted by
 * orphans" can be bookmarked and shared.
 */
export type SortDir = "asc" | "desc";

export interface SortState {
  key: string | null;
  dir: SortDir;
}

/** A column's value accessor. A string return uses locale-aware
 comparison; a number compares directly. */
export type SortAccessors<T> = Record<string, (row: T) => string | number | boolean>;

function compare(a: string | number | boolean, b: string | number | boolean): number {
  if (typeof a === "string" && typeof b === "string") return a.localeCompare(b, "zh-CN");
  return Number(a) - Number(b);
}

export function useSort<T>(
  rows: T[],
  accessors: SortAccessors<T>,
  /** The URL param name. When a page has two tables, each must use a
  different name or they'll clobber each other. */
  paramKey = "sort",
): {
  sorted: T[];
  state: SortState;
  toggle: (key: string) => void;
} {
  const [raw, setRaw] = useParam(paramKey);

  const state = useMemo<SortState>(() => {
    const [key, dir] = raw.split(":");
    if (!key || !(key in accessors)) return { key: null, dir: "asc" };
    return { key, dir: dir === "desc" ? "desc" : "asc" };
  }, [raw, accessors]);

  const sorted = useMemo(() => {
    if (!state.key) return rows;
    const get = accessors[state.key];
    const sign = state.dir === "asc" ? 1 : -1;
    // copies before sorting — sorting in place would mutate the caller's
    // own array, which may be a memoized slice of the snapshot upstream
    return [...rows].sort((a, b) => sign * compare(get(a), get(b)));
  }, [rows, accessors, state]);

  const toggle = useCallback(
    (key: string) => {
      // a three-state cycle: ascending, descending, back to the default
      // order. Without that third state, clicking once would strand a
      // person away from the backend's own pre-sorted order forever — and
      // that order is often the most informative one, like severity descending
      if (state.key !== key) setRaw(`${key}:asc`);
      else if (state.dir === "asc") setRaw(`${key}:desc`);
      else setRaw("");
    },
    [state, setRaw],
  );

  return { sorted, state, toggle };
}
