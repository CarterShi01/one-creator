export type Principal = (
  | { kind: "founder"; id: string }
  | { kind: "partner"; id: string; projects: string[] }
) & {
  credential?: string;
  identity?: { email: string; displayName: string };
  permissions: string[];
  permissionRevision: number;
  accessRevision: number;
};

export interface AccountUser {
  id: string;
  identity?: { email: string; displayName: string };
  role: "owner" | "member";
  session_epoch: number;
  effective_permissions: string[];
  permission_revision: number;
  access_revision?: number;
}

export function roleToKind(role: AccountUser["role"]): Principal["kind"] {
  return role === "owner" ? "founder" : "partner";
}

export function kindToRole(kind: Principal["kind"]): AccountUser["role"] {
  return kind === "founder" ? "owner" : "member";
}

export function principalOf(user: AccountUser, projects: string[], credential: string): Principal {
  const common = {
    credential,
    ...(user.identity ? { identity: user.identity } : {}),
    permissions: user.effective_permissions,
    permissionRevision: user.permission_revision,
    accessRevision: user.access_revision ?? 0,
  };
  return user.role === "owner"
    ? { kind: "founder", id: user.id, ...common }
    : { kind: "partner", id: user.id, projects, ...common };
}

export function hasPermission(principal: Principal, permission: string): boolean {
  return principal.permissions.includes(permission);
}

export function ownedBy(owner: string | null, principal: Principal): boolean {
  return owner !== null && owner === principal.id;
}
