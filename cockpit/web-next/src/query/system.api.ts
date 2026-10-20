import type { SystemPage } from "@oc/contract/experience";
import type { RuntimeConnectionSetup, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import type { ExternalToolsPage } from "@oc/contract/external-tools";
import { apiClient } from "./api-client";

export interface HandRecord {
  readonly label: string; readonly engine: string; readonly issued_at: string | null;
  readonly last_seen: string | null; readonly revoked: boolean;
}
export interface CapabilityDefinition { readonly id: string; readonly label: string; readonly description: string; readonly risk: string; readonly default_profiles: readonly string[]; }
export type TenantRole = "owner" | "admin" | "member" | "auditor";
export type ProjectRole = "owner" | "editor" | "contributor" | "viewer";
export interface ProjectMembership {
  readonly project_id: string; readonly role: ProjectRole;
  readonly status: "pending" | "active" | "suspended" | "removed"; readonly revision: number;
}
export interface AccountMember {
  readonly id: string; readonly display_name: string;
  readonly account_role: "owner" | "member"; readonly status: "invited" | "active" | "suspended";
  readonly tenant_role: TenantRole | null;
  readonly membership_status: "pending" | "active" | "suspended" | "removed" | "unprovisioned";
  readonly membership_revision: number;
  readonly permission_profile: string | null;
  readonly permission_overrides: Readonly<Record<string, boolean>>;
  readonly permission_revision: number; readonly effective_permissions: readonly string[];
  readonly project_memberships: readonly ProjectMembership[];
}
export interface PasswordResetRequest { readonly user_id: string; readonly requested_at: string; readonly expires_at: string; }
export interface MembersPage {
  readonly ok: true; readonly tenant_id: string; readonly users: readonly AccountMember[];
  readonly password_reset_requests: readonly PasswordResetRequest[];
  readonly catalog: {
    readonly version: number;
    readonly profiles: readonly { readonly id: string; readonly label: string; readonly description: string }[];
    readonly capabilities: readonly CapabilityDefinition[];
    readonly role_derived_capabilities: readonly { readonly id: string; readonly roles: readonly TenantRole[]; readonly delegable: false }[];
  };
}
export interface MyAccess {
  readonly ok: true; readonly tenant_id: string; readonly principal_id: string;
  readonly tenant_role: TenantRole; readonly capabilities: readonly string[];
  readonly access_revision: number; readonly permission_revision: number;
  readonly memberships: readonly { readonly scope_kind: string; readonly scope_ref: string; readonly role: string; readonly revision: number }[];
}
export const systemApi = {
  connectionSetup: (signal?: AbortSignal) => apiClient.get<RuntimeConnectionSetup>("/runtime/connection-setup", signal),
  onboarding: (signal?: AbortSignal) => apiClient.get<RuntimeOnboarding>("/runtime/onboarding", signal),
  status: (signal?: AbortSignal) => apiClient.get<SystemPage>("/system/status", signal),
  externalTools: (signal?: AbortSignal) => apiClient.get<ExternalToolsPage>("/system/external-tools", signal),
  hands: (signal?: AbortSignal) => apiClient.get<{ hands: HandRecord[] }>("/hands", signal),
  myAccess: (signal?: AbortSignal) => apiClient.get<MyAccess>("/my-permissions", signal),
  members: (signal?: AbortSignal) => apiClient.get<MembersPage>("/members", signal),
  inviteMember: (userId: string, displayName: string) => apiClient.request<{ ok: true; code: string; user: AccountMember }>("/members/invite", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: userId, display_name: displayName }),
  }),
  updateMemberPermissions: (member: AccountMember, permissionOverrides: Readonly<Record<string, boolean>>) => apiClient.request<{ ok: true; changed: boolean; user: AccountMember }>("/members/permissions", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: member.id, permission_profile: member.permission_profile ?? "full-collaborator", permission_overrides: permissionOverrides, expected_revision: member.permission_revision }),
  }),
  updateMemberRole: (member: AccountMember, role: TenantRole) => apiClient.request<{ ok: true; user: AccountMember }>("/members/role", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: member.id, role, expected_revision: member.membership_revision }),
  }),
  updateMemberStatus: (userId: string, status: "active" | "suspended") => apiClient.request<{ ok: true; user: AccountMember }>("/members/status", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: userId, status }),
  }),
  issuePasswordReset: (userId: string) => apiClient.request<{ ok: true; code: string; expires_in: number; user: AccountMember }>("/members/password-reset", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: userId, ttl_minutes: 30 }),
  }),
  updateProjectMembership: (projectId: string, principalId: string, role: ProjectRole, expectedRevision?: number) => apiClient.request<{ ok: true }>(`/project-access/${encodeURIComponent(projectId)}/members`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ principal_id: principalId, role, ...(expectedRevision == null ? {} : { expected_revision: expectedRevision }) }),
  }),
  removeProjectMembership: (projectId: string, principalId: string, expectedRevision: number) => apiClient.request<{ ok: true }>(`/project-access/${encodeURIComponent(projectId)}/members`, {
    method: "DELETE", headers: { "content-type": "application/json" }, body: JSON.stringify({ principal_id: principalId, expected_revision: expectedRevision }),
  }),
  issueHand: (label: string, engine: string) => apiClient.request<{ ok: true; label: string; engine: string; install_command: string; token_shown_once: true }>("/hands", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ label, engine }),
  }),
  revokeHand: (label: string) => apiClient.request<{ ok: true; note: string }>(`/hands/${encodeURIComponent(label)}`, { method: "DELETE" }),
};
