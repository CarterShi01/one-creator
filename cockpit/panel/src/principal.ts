import type { CockpitSnapshot } from "../../contract/cockpit.js";

export type Principal = (
  | { kind: "founder"; id: string }
  | { kind: "partner"; id: string; projects: string[] }
) & { credential?: string };

export interface AccountUser {
  id: string;
  role: "owner" | "member";
  session_epoch: number;
}

export function roleToKind(role: AccountUser["role"]): Principal["kind"] {
  return role === "owner" ? "founder" : "partner";
}

export function kindToRole(kind: Principal["kind"]): AccountUser["role"] {
  return kind === "founder" ? "owner" : "member";
}

export function principalOf(user: AccountUser, projects: string[], credential: string): Principal {
  return user.role === "owner"
    ? { kind: "founder", id: user.id, credential }
    : { kind: "partner", id: user.id, projects, credential };
}

export function workItemOwner(item: { created_by?: string | null }): string | null {
  const ref = String(item.created_by ?? "");
  for (const scheme of ["principal://", "agent://"]) {
    if (ref.startsWith(scheme)) return ref.slice(scheme.length) || null;
  }
  return null;
}

export function ownedBy(owner: string | null, principal: Principal): boolean {
  return owner !== null && owner === principal.id;
}

/** OC App already returns an identity-scoped read model. */
export function scopeCockpit(snapshot: CockpitSnapshot, principal: Principal): CockpitSnapshot {
  void principal;
  return snapshot;
}
