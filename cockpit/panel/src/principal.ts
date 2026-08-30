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

export function ownedBy(owner: string | null, principal: Principal): boolean {
  return owner !== null && owner === principal.id;
}
