import { useEffect, useSyncExternalStore } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import type { HostConnection } from "@/platform/connection";
import { useConnectionState } from "@/query/connection-state";

/**
 * Which host this window works on, as the person knows it: the host name, or
 * 这台电脑 for an OC on this computer. Shown at the top left and in the window
 * title; read from the application's connection, or from the address in a browser.
 */
export interface HostIdentity {
  /** 这台电脑, a host name, or null while unknown. */
  readonly label: string | null;
  readonly placement: "local" | "remote" | null;
  readonly endpoint: string | null;
  /** ok: connected and allowed · wait: connecting or checking · bad: cannot reach or not allowed. */
  readonly tone: "ok" | "wait" | "bad";
  readonly status: string;
  /** False in a browser: it is the host it was opened from and cannot switch. */
  readonly switchable: boolean;
}

let connection: HostConnection | null = null;
let started = false;
const listeners = new Set<() => void>();

function start(): void {
  const bridge = getPlatformBridge().connection;
  if (started || !bridge) return;
  started = true;
  const set = (value: HostConnection) => { connection = value; for (const listener of listeners) listener(); };
  bridge.observe(set);
  void bridge.read().then(set, () => undefined);
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function hostName(endpoint: string | null): string | null {
  if (!endpoint) return null;
  try { return new URL(endpoint).host; } catch { return null; }
}

export function describeHost(value: HostConnection | null, online: boolean, browserHost: string | null): HostIdentity {
  if (!value) {
    return { label: browserHost, placement: browserHost ? "remote" : null, endpoint: browserHost ? `https://${browserHost}` : null,
      tone: online ? "ok" : "bad", status: online ? "已连接" : "连不上", switchable: false };
  }
  const local = value.placement === "local";
  const label = local ? "这台电脑" : hostName(value.endpoint);
  const reachable = value.phase === "ready" && online;
  const allowed = value.authorization === "signed_in" && value.compatible !== false;
  const tone = reachable && allowed ? "ok" : value.phase === "offline" || value.authorization === "waiting" || value.authorization === "unknown" ? "wait" : "bad";
  const status = !online || !reachable ? (value.phase === "stopped" ? "已停止" : value.phase === "offline" ? "正在连接" : "连不上")
    : value.compatible === false ? "版本对不上" : !allowed ? "未授权" : "已连接";
  return { label, placement: value.placement, endpoint: value.endpoint, tone, status, switchable: true };
}

export function useHostIdentity(): HostIdentity {
  useEffect(start, []);
  const value = useSyncExternalStore(subscribe, () => connection, () => null);
  const { network } = useConnectionState();
  const online = network !== "offline" && (typeof navigator === "undefined" || navigator.onLine !== false);
  const browserHost = getPlatformBridge().connection ? null : typeof window === "undefined" ? null : window.location.host || null;
  return describeHost(value, online, browserHost);
}
