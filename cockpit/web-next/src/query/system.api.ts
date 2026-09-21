import type { DeskPage, SystemPage } from "@oc/contract/experience";
import type { ContentSearchResult } from "@oc/contract/content-search";
import type { RuntimeConnectionSetup, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import type { ExternalToolsPage } from "@oc/contract/external-tools";
import { apiClient } from "./api-client";

export interface HandRecord {
  readonly label: string; readonly engine: string; readonly issued_at: string | null;
  readonly last_seen: string | null; readonly revoked: boolean;
}
export interface PermissionDefinition { readonly id: string; readonly label: string; readonly description: string; readonly risk: string; readonly default_profiles: readonly string[]; }
export interface AccountMember { readonly id: string; readonly display_name: string; readonly role: "owner" | "member"; readonly status: "invited" | "active" | "suspended"; readonly permission_profile: string; readonly permission_overrides: Readonly<Record<string, boolean>>; readonly permission_revision: number; readonly effective_permissions: readonly string[]; }
export interface PasswordResetRequest { readonly user_id: string; readonly requested_at: string; readonly expires_at: string; }
export interface MembersPage { readonly ok: true; readonly users: readonly AccountMember[]; readonly password_reset_requests: readonly PasswordResetRequest[]; readonly catalog: { readonly version: number; readonly permissions: readonly PermissionDefinition[] }; }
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
  externalTools: (signal?: AbortSignal) => apiClient.get<ExternalToolsPage>("/system/external-tools", signal),
  hands: (signal?: AbortSignal) => apiClient.get<{ hands: HandRecord[] }>("/hands", signal),
  members: (signal?: AbortSignal) => apiClient.get<MembersPage>("/members", signal),
  inviteMember: (userId: string, displayName: string) => apiClient.request<{ ok: true; code: string; user: AccountMember }>("/members/invite", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: userId, display_name: displayName }),
  }),
  updateMemberPermissions: (member: AccountMember, permissionOverrides: Readonly<Record<string, boolean>>) => apiClient.request<{ ok: true; changed: boolean; user: AccountMember }>("/members/permissions", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: member.id, permission_profile: member.permission_profile, permission_overrides: permissionOverrides, expected_revision: member.permission_revision }),
  }),
  updateMemberStatus: (userId: string, status: "active" | "suspended") => apiClient.request<{ ok: true; user: AccountMember }>("/members/status", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: userId, status }),
  }),
  issuePasswordReset: (userId: string) => apiClient.request<{ ok: true; code: string; expires_in: number; user: AccountMember }>("/members/password-reset", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: userId, ttl_minutes: 30 }),
  }),
  issueHand: (label: string, engine: string) => apiClient.request<{ ok: true; label: string; engine: string; install_command: string; token_shown_once: true }>("/hands", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ label, engine }),
  }),
  revokeHand: (label: string) => apiClient.request<{ ok: true; note: string }>(`/hands/${encodeURIComponent(label)}`, { method: "DELETE" }),
  desk: (signal?: AbortSignal) => apiClient.get<DeskPage>("/desk", signal),
  searchDesk: (query: string, path: string, signal?: AbortSignal) => apiClient.get<ContentSearchResult>(`/desk/search?${new URLSearchParams({ query, path, limit: "20" })}`, signal),
  listDesk: (path: string, signal?: AbortSignal) => apiClient.get<DeskListing>(`/desk/list?path=${encodeURIComponent(path)}&limit=200`, signal),
  statDesk: (path: string, signal?: AbortSignal) => apiClient.get<{ ok: boolean; entry?: DeskEntry }>(`/desk/stat?path=${encodeURIComponent(path)}`, signal),
  readDesk: (path: string, signal?: AbortSignal) => apiClient.get<DeskFileResult>(`/desk/read?path=${encodeURIComponent(path)}&byte_budget=262144`, signal),
  mkdirDesk: (path: string) => deskMutation("mkdir", { path }),
  writeDesk: (path: string, content: string, encoding: "utf-8" | "base64" = "utf-8") => deskMutation("write", { path, content, encoding }),
  moveDesk: (source: string, target: string, expectedEtag: string) => deskMutation("move", { source, target, expected_etag: expectedEtag }),
  trashDesk: (path: string, expectedEtag: string) => deskMutation("trash", { path, expected_etag: expectedEtag }),
  restoreDesk: (trashId: string) => deskMutation("restore", { trash_id: trashId }),
};
