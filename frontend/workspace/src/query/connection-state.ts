import { useSyncExternalStore } from "react";
import type { ResourceStreamState } from "../platform/resource-changes";

export interface ConnectionState {
  readonly live: ResourceStreamState;
  readonly network: "unknown" | "online" | "offline";
  readonly cacheError: string | null;
  readonly stale: boolean;
  readonly identityVerified: boolean;
  readonly transitioning: boolean;
  readonly compatible: boolean;
  readonly compatibilityError: string | null;
  readonly actionError: string | null;
  readonly actionNotice: { readonly principalId: string; readonly message: string; readonly detail?: string } | null;
}
let state: ConnectionState = { live: "idle", network: "unknown", cacheError: null, stale: false, identityVerified: true, transitioning: false, compatible: true, compatibilityError: null, actionError: null, actionNotice: null };
const listeners = new Set<() => void>();

export function connectionState(): ConnectionState { return state; }
export function updateConnectionState(patch: Partial<ConnectionState>): void {
  const next = { ...state, ...patch };
  if (next.network === state.network && next.cacheError === state.cacheError && next.stale === state.stale
      && next.identityVerified === state.identityVerified && next.transitioning === state.transitioning
      && next.compatible === state.compatible && next.compatibilityError === state.compatibilityError
      && next.actionError === state.actionError && next.actionNotice === state.actionNotice
      && next.live === state.live) return;
  state = next;
  for (const listener of listeners) listener();
}
export function useConnectionState(): ConnectionState {
  return useSyncExternalStore(observeConnectionState, connectionState, connectionState);
}
export function observeConnectionState(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
