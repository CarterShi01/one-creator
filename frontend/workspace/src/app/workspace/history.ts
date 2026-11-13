import { useEffect, useSyncExternalStore } from "react";
import { recordDiagnostic } from "../../platform/diagnostics";
import { queryClient } from "../../query/client";
import { persistenceKey } from "../../state/persistence/namespace";
import { currentWorkspaceHref } from "./workspace-route";
import { connectionState } from "../../query/connection-state";

interface ScrollPoint { readonly selector: string; readonly top: number; readonly left: number; }
interface FocusPoint { readonly selector: string; readonly start: number | null; readonly end: number | null; }
interface ViewSnapshot { readonly scope: string; readonly href: string; readonly points: readonly ScrollPoint[]; readonly focus: FocusPoint | null; }
export interface RecentDestination { readonly href: string; readonly label: string; }
const panes = ["html", ".oc-desktop-workspace__canvas", ".oc-context-shell__workspace", ".oc-floorplan__main", ".oc-floorplan__primary", ".oc-floorplan__secondary", ".oc-floorplan__detail", ".oc-floorplan-detail-dialog", ".oc-files-text"];
const listeners = new Set<() => void>();
let recent: readonly RecentDestination[] = [];

export function useRecentDestinations(): readonly RecentDestination[] {
  return useSyncExternalStore((listener) => { listeners.add(listener); return () => listeners.delete(listener); }, () => recent);
}
function setRecent(value: readonly RecentDestination[]) {
  recent = value;
  for (const listener of listeners) listener();
}
function stateRecord(): Record<string, unknown> {
  const value: unknown = window.history.state;
  return value && typeof value === "object" && !Array.isArray(value) ? { ...value } : {};
}
function scrollElement(selector: string): HTMLElement | null {
  return selector.startsWith("virtual:")
    ? [...document.querySelectorAll<HTMLElement>("[data-scroll-restoration-key]")].find((element) => element.dataset.scrollRestorationKey === selector.slice(8)) ?? null
    : document.querySelector<HTMLElement>(selector);
}
function isView(value: unknown): value is ViewSnapshot {
  if (!value || typeof value !== "object" || !("scope" in value) || typeof value.scope !== "string"
    || !("href" in value) || typeof value.href !== "string" || !("points" in value) || !Array.isArray(value.points)
    || !("focus" in value)) return false;
  return value.points.every((point) => point && typeof point === "object" && typeof point.selector === "string"
    && (panes.includes(point.selector) || point.selector.startsWith("virtual:") && point.selector.length <= 512)
    && Number.isFinite(point.top) && Number.isFinite(point.left)) && (value.focus === null
      || (typeof value.focus === "object" && "selector" in value.focus && typeof value.focus.selector === "string"
        && "start" in value.focus && (value.focus.start === null || typeof value.focus.start === "number")
        && "end" in value.focus && (value.focus.end === null || typeof value.focus.end === "number")));
}

export function useWorkspaceHistory(scope: string): void {
  useEffect(() => {
    const key = persistenceKey("next", scope, "recent", 1);
    let warned = false, frame = 0, restoring = false, stopped = false;
    let pending: ViewSnapshot | null = null;
    let lastFocus: FocusPoint | null = null;
    let href = currentWorkspaceHref();
    const failure = () => {
      if (warned) return;
      warned = true;
      recordDiagnostic("error", { event: "window-state-error", error: "Error" }, null);
      console.warn("OC navigation restoration unavailable");
    };
    try {
      const raw = window.sessionStorage.getItem(key);
      const value: unknown = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(value) || !value.every((item) => item && typeof item === "object"
        && typeof item.href === "string" && item.href.startsWith("/cockpit") && typeof item.label === "string")) {
        throw new TypeError("Invalid recent destinations");
      }
      setRecent(value.slice(0, 20));
    } catch { failure(); setRecent([]); }

    const remember = () => {
      if (connectionState().transitioning) return;
      if (window.location.pathname !== "/cockpit") return;
      const title = document.querySelector<HTMLElement>("[data-workspace-surface] h1")?.textContent?.trim()
        || document.title.split("·")[0]?.trim() || "工作面";
      if (title.startsWith("正在")) return;
      const current = currentWorkspaceHref();
      const next = [{ href: current, label: title.slice(0, 120) }, ...recent.filter((item) => item.href !== current)].slice(0, 20);
      setRecent(next);
      try { window.sessionStorage.setItem(key, JSON.stringify(next)); } catch { failure(); }
    };
    const save = () => {
      if (stopped || restoring || pending || connectionState().transitioning || currentWorkspaceHref() !== href || window.location.pathname !== "/cockpit") return;
      const active = document.activeElement;
      if (active instanceof Element && active.closest('[role="dialog"][aria-modal="true"], [role="alertdialog"], [role="menu"], [role="listbox"]')) return;
      const inPage = active instanceof HTMLElement && Boolean(active.closest("#oc-next-workspace, .oc-context-shell__workspace, .oc-floorplan-detail-dialog"));
      const selector = active instanceof HTMLElement && active.dataset.restorationKey
        ? `[data-restoration-key="${CSS.escape(active.dataset.restorationKey)}"]`
        : active instanceof HTMLElement && active.getAttribute("aria-label") ? `[aria-label="${CSS.escape(active.getAttribute("aria-label")!)}"]`
        : active instanceof HTMLElement && active.id ? `#${CSS.escape(active.id)}` : null;
      if (inPage && selector) lastFocus = {
        selector, start: active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement ? active.selectionStart : null,
        end: active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement ? active.selectionEnd : null,
      };
      const value: ViewSnapshot = { scope, href, focus: lastFocus, points: panes.flatMap((selector) => {
        const element = document.querySelector<HTMLElement>(selector);
        return element ? [{ selector, top: element.scrollTop, left: element.scrollLeft }] : [];
      }).concat([...document.querySelectorAll<HTMLElement>("[data-scroll-restoration-key]")].filter((element) => element.getClientRects().length > 0)
        .map((element) => ({ selector: `virtual:${element.dataset.scrollRestorationKey}`, top: element.scrollTop, left: element.scrollLeft }))) };
      try { window.history.replaceState({ ...stateRecord(), ocView: value }, "", href); } catch { failure(); }
    };
    const restore = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        if (stopped) return;
        remember();
        if (!pending) return;
        restoring = true;
        const value = pending;
        for (const point of value.points) {
          const element = scrollElement(point.selector);
          if (element) { element.scrollTop = Math.max(0, point.top); element.scrollLeft = Math.max(0, point.left); }
        }
        const target = value.focus ? document.querySelector<HTMLElement>(value.focus.selector) : null;
        target?.focus({ preventScroll: true });
        if (value.focus && target && (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement)
          && target.selectionStart !== null && value.focus.start !== null && value.focus.end !== null) {
          target.setSelectionRange(value.focus.start, value.focus.end);
        }
        const ready = (!value.focus || Boolean(target)) && value.points.every((point) => {
          const element = scrollElement(point.selector);
          return Boolean(element && element.scrollHeight - element.clientHeight >= point.top);
        });
        if (ready) pending = null;
        requestAnimationFrame(() => { restoring = false; });
      });
    };
    const update = () => {
      href = currentWorkspaceHref();
      const value = stateRecord().ocView;
      pending = isView(value) && value.scope === scope && value.href === href ? value : null;
      lastFocus = pending?.focus ?? null;
      restore();
    };
    const capture = () => { if (!restoring) save(); };
    const interact = () => { if (pending) { pending = null; restoring = false; save(); } };
    const stopQueries = queryClient.getQueryCache().subscribe((event) => {
      if (event.type === "updated" && event.action.type === "success") restore();
    });
    const original = window.history.scrollRestoration;
    window.history.scrollRestoration = "manual";
    window.addEventListener("cockpit-before-navigate", save);
    window.addEventListener("cockpit-route-change", update);
    window.addEventListener("popstate", update);
    document.addEventListener("scroll", capture, true);
    document.addEventListener("focusin", capture);
    document.addEventListener("selectionchange", capture);
    document.addEventListener("wheel", interact, { passive: true });
    document.addEventListener("pointerdown", interact, true);
    document.addEventListener("keydown", interact, true);
    update();
    return () => {
      save(); stopped = true; cancelAnimationFrame(frame); stopQueries();
      window.history.scrollRestoration = original;
      window.removeEventListener("cockpit-before-navigate", save);
      window.removeEventListener("cockpit-route-change", update);
      window.removeEventListener("popstate", update);
      document.removeEventListener("scroll", capture, true);
      document.removeEventListener("focusin", capture);
      document.removeEventListener("selectionchange", capture);
      document.removeEventListener("wheel", interact);
      document.removeEventListener("pointerdown", interact, true);
      document.removeEventListener("keydown", interact, true);
      setRecent([]);
    };
  }, [scope]);
}
