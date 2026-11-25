import { useEffect, useSyncExternalStore } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import { appUpdateReady, type AppUpdateState } from "@/platform/app-updates";

/**
 * The OC application's update state, shared by 应用设置 › 关于与更新 and the
 * mark beside 应用设置 at the bottom left. One subscription for the window.
 */
let current: AppUpdateState | null = null;
let started = false;
const listeners = new Set<() => void>();

function set(value: AppUpdateState): void {
  current = value;
  for (const listener of listeners) listener();
}

function start(): void {
  const updates = getPlatformBridge().updates;
  if (started || !updates) return;
  started = true;
  updates.observe(set);
  void updates.status().then(set, () => undefined);
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function useAppUpdate(): { readonly update: AppUpdateState | null; readonly setUpdate: (value: AppUpdateState) => void } {
  useEffect(start, []);
  const update = useSyncExternalStore(subscribe, () => current, () => null);
  return { update, setUpdate: set };
}

/** True once a verified update waits for a restart. */
export function useAppUpdateReady(): boolean {
  return appUpdateReady(useAppUpdate().update);
}
