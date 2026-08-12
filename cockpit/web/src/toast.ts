import { createContext, useContext } from "react";

/**
 * Toast's context and types live in their own file.
 *
 * Not fastidiousness: when a component file exports both a component and a
 * non-component hook, fast refresh breaks for the whole module — editing
 * one line of toast styling would force a full page reload, wiping out
 * whatever UI state was being debugged. The rule that a file exports only
 * components has a real cost when violated, not just a style preference.
 */
export type ToastTone = "info" | "ok" | "warn" | "crit";

export interface ToastInput {
  message: string;
  tone?: ToastTone;
  /** An in-place undo/navigate action, closing the toast on click. */
  action?: { label: string; onAct: () => void };
  /** Default duration: 7s with an action (enough to read and click),
  3.2s without one. */
  timeoutMs?: number;
  /**
   * A toast with the same key replaces the previous one rather than
   * queuing — pressing dismiss five times in a row should show one
   * counter incrementing, not five identical toasts stacked on screen.
   */
  key?: string;
}

export const ToastCtx = createContext<(t: ToastInput) => void>(() => {});

/** Fires a toast, callable from any component with no prop drilling required. */
export function useToast(): (t: ToastInput) => void {
  return useContext(ToastCtx);
}
