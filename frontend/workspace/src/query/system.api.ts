import type { SystemPage } from "@oc/contract/experience";
import type { RuntimeConnectionSetup, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import type { ExternalToolsPage } from "@oc/contract/external-tools";
import type { InstanceAddress, InstanceAddressRequest } from "@oc/contract/instance-address";
import { apiClient } from "./api-client";
import { currentPrincipal, deploymentAddresses, ocReader } from "./views/client";
import { hands, issueHand, memberCommand, membersPage, projectAccess, revokeHand } from "./views/routes";
import { runtimeConnectionSetup, runtimeOnboarding } from "./views/runtime";
import { systemStatusPage } from "./views/space";

export type { HandRecord } from "./views/routes";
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
export interface MembersPage {
  readonly ok: true; readonly tenant_id: string; readonly users: readonly AccountMember[];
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
  connectionSetup: async (signal?: AbortSignal): Promise<RuntimeConnectionSetup> =>
    runtimeConnectionSetup(ocReader, await currentPrincipal(signal), await deploymentAddresses()),
  onboarding: async (signal?: AbortSignal): Promise<RuntimeOnboarding> =>
    runtimeOnboarding(ocReader, await currentPrincipal(signal), await deploymentAddresses()),
  status: async (signal?: AbortSignal): Promise<SystemPage> => systemStatusPage(ocReader, await currentPrincipal(signal)),
  externalTools: (signal?: AbortSignal) => apiClient.get<ExternalToolsPage>("/v1/system/external-tools", signal),
  address: (signal?: AbortSignal) => apiClient.get<InstanceAddress>("/v1/system/address", signal),
  changeAddress: (request: InstanceAddressRequest) => apiClient.request<InstanceAddress>("/v1/system/address", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
  }),
  hands: (_signal?: AbortSignal) => hands(ocReader),
  myAccess: (signal?: AbortSignal) => apiClient.get<MyAccess>("/v1/account/access", signal),
  members: (_signal?: AbortSignal) => membersPage<MembersPage>(ocReader),
  inviteMember: (userId: string, email: string, displayName: string) =>
    memberCommand<{ ok: true; email: string; expires_at: string; user: AccountMember }>(ocReader, "invite",
      { user_id: userId, email, display_name: displayName }),
  updateMemberPermissions: (member: AccountMember, permissionOverrides: Readonly<Record<string, boolean>>) =>
    memberCommand<{ ok: true; changed: boolean; user: AccountMember }>(ocReader, "permissions",
      { user_id: member.id, permission_profile: member.permission_profile ?? "full-collaborator", permission_overrides: permissionOverrides, expected_revision: member.permission_revision }),
  updateMemberRole: (member: AccountMember, role: TenantRole) =>
    memberCommand<{ ok: true; user: AccountMember }>(ocReader, "role",
      { user_id: member.id, role, expected_revision: member.membership_revision }),
  updateMemberStatus: (userId: string, status: "active" | "suspended") =>
    memberCommand<{ ok: true; user: AccountMember }>(ocReader, "status", { user_id: userId, status }),
  revokeMemberSessions: (userId: string) =>
    memberCommand<{ ok: true; user: AccountMember }>(ocReader, "revoke-sessions", { user_id: userId }),
  updateProjectMembership: (projectId: string, principalId: string, role: ProjectRole, expectedRevision?: number) =>
    projectAccess<{ ok: true }>(ocReader, projectId, "POST",
      { principal_id: principalId, role, ...(expectedRevision == null ? {} : { expected_revision: expectedRevision }) }),
  removeProjectMembership: (projectId: string, principalId: string, expectedRevision: number) =>
    projectAccess<{ ok: true }>(ocReader, projectId, "DELETE", { principal_id: principalId, expected_revision: expectedRevision }),
  issueHand: async (label: string, engine: string) =>
    issueHand(ocReader, (await deploymentAddresses()).publicOrigin, label, engine),
  revokeHand: (label: string) => revokeHand(ocReader, label),
};
