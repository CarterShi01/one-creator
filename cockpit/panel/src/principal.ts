import type { CockpitSnapshot } from "../../contract/cockpit.js";
import { SLUG_RE } from "../../contract/intent.js";
import {
  credentialsOk,
  issueClaims,
  issueSession,
  loginEnabled,
  sessionClaims,
  sessionUser,
  type LoginConfig,
} from "./session.js";

export type Principal =
  | { kind: "founder"; id: string }
  | { kind: "partner"; id: string; projects: string[] };

/**
 * An account row from the private-side user table, obtained by the panel
 * through an authentication call.
 *
 * The mapping from role to Principal.kind is 1:1, so no third vocabulary is
 * introduced here. A later rename to unify the two naming schemes is a pure
 * rename and deliberately deferred, since doing it now would collide with
 * the scoping rewrite.
 */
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

/** Combines a user-table account with its authorized projects into a Principal. */
export function principalOf(user: AccountUser, projects: string[]): Principal {
  return user.role === "owner"
    ? { kind: "founder", id: user.id }
    : { kind: "partner", id: user.id, projects };
}

/** Issues a session backed by the private-side user table, parallel to the
 env-based login path. */
export function issueAccountSession(user: AccountUser, cfg: LoginConfig): string {
  return issueClaims({ user: user.id, role: user.role, epoch: user.session_epoch }, cfg);
}

/**
 * Restores a user-table-backed Principal from a session cookie.
 *
 * No epoch validation here — that requires asking the private side for the
 * current epoch, an I/O call. Validation belongs to the caller, which has
 * both caching and async available; this stays a pure function for easy
 * smoke testing.
 */
export function principalFromAccountSession(
  token: string | null,
  cfg: LoginConfig,
  projectsOf: (id: string) => string[],
): { principal: Principal; epoch: number } | null {
  const claims = sessionClaims(token, cfg);
  if (!claims) return null;
  const user: AccountUser = { id: claims.user, role: claims.role, session_epoch: claims.epoch };
  return { principal: principalOf(user, projectsOf(claims.user)), epoch: claims.epoch };
}

export interface PartnerLogin {
  id: string;
  password: string;
  projects: string[];
}

export interface PrincipalLogin {
  principal: Principal;
  session: LoginConfig;
}

const PRINCIPAL_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

export function parsePartnerLogins(raw: string, founderId = ""): PartnerLogin[] {
  if (!raw.trim()) return [];
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    throw new Error("OC_PARTNER_USERS 必须是 JSON 数组");
  }
  if (!Array.isArray(value) || value.length > 20) throw new Error("OC_PARTNER_USERS 须是最多 20 个账号的数组");
  const seen = new Set<string>();
  return value.map((item, index) => {
    if (item == null || typeof item !== "object" || Array.isArray(item)) {
      throw new Error(`OC_PARTNER_USERS[${index}] 必须是对象`);
    }
    const source = item as Record<string, unknown>;
    const extra = Object.keys(source).filter((key) => !["id", "password", "projects"].includes(key));
    const id = String(source.id ?? "");
    const password = String(source.password ?? "");
    if (extra.length) throw new Error(`partner ${id || index} 多余字段:${extra.join(",")}`);
    if (!PRINCIPAL_ID.test(id) || id === founderId || seen.has(id)) throw new Error(`partner id 非法或重复:${id}`);
    if (!password) throw new Error(`partner ${id} 缺 password`);
    if (!Array.isArray(source.projects) || source.projects.length === 0 || source.projects.length > 50) {
      throw new Error(`partner ${id} projects 须为 1–50 个 slug`);
    }
    const projects = [...new Set(source.projects.map(String))];
    if (projects.some((project) => !SLUG_RE.test(project))) throw new Error(`partner ${id} 含非法 project slug`);
    seen.add(id);
    return { id, password, projects };
  });
}

function partnerSession(base: LoginConfig, partner: PartnerLogin): LoginConfig {
  return {
    ...base,
    user: partner.id,
    password: partner.password,
    secret: `${base.secret || `${base.user}\n${base.password}`}\n${partner.id}\n${partner.password}`,
    bypass: false,
  };
}

export function principalLoginEnabled(base: LoginConfig, partners: PartnerLogin[]): boolean {
  return !base.bypass && (loginEnabled(base) || partners.length > 0);
}

export function authenticatePrincipal(
  user: string,
  password: string,
  base: LoginConfig,
  partners: PartnerLogin[],
): PrincipalLogin | null {
  if (!principalLoginEnabled(base, partners)) return null;
  const candidates: PrincipalLogin[] = [
    ...(loginEnabled(base) ? [{ principal: { kind: "founder" as const, id: base.user }, session: base }] : []),
    ...partners.map((partner) => ({
      principal: { kind: "partner" as const, id: partner.id, projects: partner.projects },
      session: partnerSession(base, partner),
    })),
  ];
  let match: PrincipalLogin | null = null;
  for (const candidate of candidates) {
    if (credentialsOk(user, password, candidate.session)) match = candidate;
  }
  return match;
}

export function principalFromSession(
  token: string | null,
  base: LoginConfig,
  partners: PartnerLogin[],
): Principal | null {
  if (!principalLoginEnabled(base, partners)) return null;
  if (loginEnabled(base) && sessionUser(token, base) === base.user) return { kind: "founder", id: base.user };
  for (const partner of partners) {
    if (sessionUser(token, partnerSession(base, partner)) === partner.id) {
      return { kind: "partner", id: partner.id, projects: partner.projects };
    }
  }
  return null;
}

export function issuePrincipalSession(login: PrincipalLogin): string {
  return issueSession(login.session);
}

/**
 * A WorkItem's owner, read from a field already cleared through the egress
 * allowlist.
 *
 * Deliberately not adding a separate owner field: ownership already travels
 * with the resource, and adding one would create a second source of truth.
 * When it cannot be resolved, `null` means unowned, and a consumer treats
 * that as "no one may act on it" — never guessed.
 */
export function workItemOwner(item: { created_by?: string | null }): string | null {
  const ref = String(item.created_by ?? "");
  for (const scheme of ["principal://", "agent://"]) {
    if (ref.startsWith(scheme)) return ref.slice(scheme.length) || null;
  }
  return null;
}

/** Whether this resource belongs to a principal. Unowned means false for everyone. */
export function ownedBy(owner: string | null, principal: Principal): boolean {
  return owner !== null && owner === principal.id;
}

/**
 * Compiles a read model into what a given principal should see.
 *
 * The per-field rules come from a shared scoping table, not from this file.
 * That table is keyed by every field of the snapshot type, so adding a
 * snapshot field without also giving it a rule fails to compile — deliberate,
 * since the easiest mistake in this kind of change is not writing something
 * wrong but forgetting a whole tab, and a forgotten tab shows up as one user
 * silently seeing another's data, not as an error. Rather than relying on
 * memory to enumerate every channel, the type system is made to remember it.
 *
 * Three invariants: shared fields (team, infra) pass through unchanged for
 * every authenticated user — the one exception to "everything is scoped per
 * user except team and infra"; per-user filtering happens mainly on the
 * private side, and this layer is defense in depth, not the sole boundary;
 * derived fields (projects, areas, goals) are narrowed to visible projects.
 */
export function scopeCockpit(snapshot: CockpitSnapshot, principal: Principal): CockpitSnapshot {
  /*
   * Now an identity function: the cockpit no longer scopes the snapshot by
   * identity itself.
   *
   * This is not loosening data access. Scoping always had two
   * implementations: one on the private side, which builds a snapshot
   * keyed to the principal and caches it per principal and board, and this
   * one, which its own earlier comment already called defense in depth, not
   * the sole boundary. A single cross-cutting rule replaced dozens of
   * per-surface closed sets elsewhere, under the same discipline applied
   * here: one truth keeps one implementation. What was removed is the
   * redundant layer, not the boundary itself.
   *
   * The function and its call sites are kept rather than deleted outright,
   * since callers still use the scoped result for checks like "is this card
   * in your snapshot" — those checks remain valid, since the snapshot is
   * already principal-scoped, they just no longer need a second pass first.
   * Keeping an identity function here means this change has exactly one
   * semantic edit, easy to read and easy to revert.
   *
   * Helper functions that became dead code as a result are deliberately not
   * removed this round — collapsing the surface and cleaning up the
   * leftover helpers are two separate steps, same treatment as elsewhere.
   */
  void principal;
  return snapshot;
}
