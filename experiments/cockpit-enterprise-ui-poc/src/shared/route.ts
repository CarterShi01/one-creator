import { useCallback, useEffect, useMemo, useSyncExternalStore } from "react";
import type { ProjectTab } from "./fixture";

const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("popstate", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("popstate", listener);
  };
}

function snapshot() {
  return window.location.search;
}

function write(patch: Record<string, string | null>, replace = false) {
  const params = new URLSearchParams(window.location.search);
  for (const [key, value] of Object.entries(patch)) {
    if (!value) params.delete(key);
    else params.set(key, value);
  }
  const url = `${window.location.pathname}?${params.toString()}`;
  if (replace) window.history.replaceState(null, "", url);
  else window.history.pushState(null, "", url);
  listeners.forEach((listener) => listener());
}

export function usePocRoute() {
  const search = useSyncExternalStore(subscribe, snapshot, () => "");
  const params = useMemo(() => new URLSearchParams(search), [search]);
  const rawTab = params.get("ptab");
  const tab: ProjectTab = rawTab === "intent" || rawTab === "memory" || rawTab === "work" ? rawTab : "overview";
  const task = params.get("task") ?? "";
  const contextOpen = params.get("context") !== "closed";

  useEffect(() => {
    if (params.has("v")) return;
    write({ v: "map", kind: "projects", obj: "project:algorithm_practice" }, true);
  }, [params]);

  const setTab = useCallback((next: ProjectTab) => {
    write({ ptab: next === "overview" ? null : next, task: null });
  }, []);
  const setTask = useCallback((id: string | null) => write({ task: id }), []);
  const setContextOpen = useCallback((open: boolean) => write({ context: open ? null : "closed" }, true), []);

  return { tab, task, contextOpen, setTab, setTask, setContextOpen };
}
