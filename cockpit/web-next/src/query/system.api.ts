import type { DeskPage, SystemPage } from "@oc/contract/experience";
import type { RuntimeConnectionSetup, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import { apiClient } from "./api-client";

export interface HandRecord {
  readonly label: string; readonly engine: string; readonly issued_at: string | null;
  readonly last_seen: string | null; readonly revoked: boolean;
}
export interface DeskEntry {
  readonly ref?: string; readonly path?: string; readonly name?: string; readonly kind?: "file" | "directory";
  readonly size?: number; readonly mtime_ns?: number; readonly mime_type?: string | null; readonly etag?: string | null;
}
export interface DeskListing { readonly ok: boolean; readonly entries?: DeskEntry[]; readonly count?: number; readonly truncated?: boolean; }
export interface DeskFileResult { readonly ok: boolean; readonly file?: DeskEntry & { readonly content?: string; readonly encoding?: "utf-8" | "base64"; readonly truncated?: boolean }; }

function deskMutation(path: string, body: Record<string, unknown>) {
  return apiClient.request<Record<string, unknown>>(`/desk/${path}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
}

export const systemApi = {
  connectionSetup: (signal?: AbortSignal) => apiClient.get<RuntimeConnectionSetup>("/runtime/connection-setup", signal),
  onboarding: (signal?: AbortSignal) => apiClient.get<RuntimeOnboarding>("/runtime/onboarding", signal),
  status: (signal?: AbortSignal) => apiClient.get<SystemPage>("/system/status", signal),
  hands: (signal?: AbortSignal) => apiClient.get<{ hands: HandRecord[] }>("/hands", signal),
  issueHand: (label: string, engine: string) => apiClient.request<{ ok: true; label: string; engine: string; install_command: string; token_shown_once: true }>("/hands", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ label, engine }),
  }),
  revokeHand: (label: string) => apiClient.request<{ ok: true; note: string }>(`/hands/${encodeURIComponent(label)}`, { method: "DELETE" }),
  desk: (signal?: AbortSignal) => apiClient.get<DeskPage>("/desk", signal),
  listDesk: (path: string, signal?: AbortSignal) => apiClient.get<DeskListing>(`/desk/list?path=${encodeURIComponent(path)}&limit=200`, signal),
  statDesk: (path: string, signal?: AbortSignal) => apiClient.get<{ ok: boolean; entry?: DeskEntry }>(`/desk/stat?path=${encodeURIComponent(path)}`, signal),
  readDesk: (path: string, signal?: AbortSignal) => apiClient.get<DeskFileResult>(`/desk/read?path=${encodeURIComponent(path)}&byte_budget=262144`, signal),
  mkdirDesk: (path: string) => deskMutation("mkdir", { path }),
  writeDesk: (path: string, content: string, encoding: "utf-8" | "base64" = "utf-8") => deskMutation("write", { path, content, encoding }),
  moveDesk: (source: string, target: string, expectedEtag: string) => deskMutation("move", { source, target, expected_etag: expectedEtag }),
  trashDesk: (path: string, expectedEtag: string) => deskMutation("trash", { path, expected_etag: expectedEtag }),
  restoreDesk: (trashId: string) => deskMutation("restore", { trash_id: trashId }),
};
