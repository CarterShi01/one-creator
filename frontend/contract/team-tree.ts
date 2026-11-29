import type { ContextureMemberDescriptorV1, ContextureNodeCatalogV1, ContextureNodeDescriptorV1 } from "./role-map.js";

/** One browser-facing Team hierarchy snapshot. Role is the only tree node;
 * execution metadata is joined by the server, never by display code. */
export interface TeamTreeProfile {
  readonly name: string;
  readonly title?: string;
  readonly origin?: string;
  readonly division: string;
  readonly hand: string;
  readonly project?: string;
  readonly is_orchestrator: boolean;
  readonly description: string;
  readonly assignable: boolean;
  readonly execution_profile?: boolean;
}

/** Human metadata omits global definition/manifest digests and instruction material. */
export interface TeamGraphVersion {
  readonly graph_id: string;
  readonly node_id: string;
  readonly revision: string;
  readonly generation_uuid: string;
  readonly skill_node_ids: readonly string[];
  readonly reference: string;
}

export interface ManagedTeamTreeProfile extends TeamTreeProfile {
  readonly assignable: false;
  readonly graph_version: TeamGraphVersion;
}

export interface ManagedTeamTreeSnapshot {
  readonly schema: "oc.team-tree/2";
  readonly content_digest: string;
  readonly source: "accepted-graph";
  readonly readiness: "read-only-metadata";
  readonly observed_at: string;
  readonly view: {
    readonly actor_id: string;
    readonly tenant_id: string;
    readonly authority_revision: string;
    readonly graph_id: string;
    readonly revision: string;
    readonly generation_uuid: string;
  };
  readonly root_ref: string;
  readonly catalog: ContextureNodeCatalogV1;
  readonly identities: readonly { readonly ref: string; readonly node_id: string; readonly profile_id?: string; readonly role_id?: string }[];
  readonly roster: readonly ManagedTeamTreeProfile[];
}

/** The managed graph is the only Team authority; there is no static Team tree. */
export type TeamTreeSnapshot = ManagedTeamTreeSnapshot;

export class TeamTreeActorMismatch extends Error {
  constructor() {
    super("Accepted Team actor differs from the current identity");
    this.name = "TeamTreeActorMismatch";
  }
}

function object(value: unknown): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) throw new Error("Invalid Team object");
  return value as Record<string, unknown>;
}
function text(value: unknown, nonempty = true): string {
  if (typeof value !== "string" || (nonempty && !value)) throw new Error("Invalid Team string");
  return value;
}
function list(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new Error("Invalid Team list");
  return value;
}
function strings(value: unknown): string[] {
  const result = list(value).map((item) => text(item));
  if (new Set(result).size !== result.length) throw new Error("Duplicate Team identity");
  return result;
}
function flag(value: unknown): boolean {
  if (typeof value !== "boolean") throw new Error("Invalid Team boolean");
  return value;
}
function counter(value: unknown): string {
  const result = text(value);
  if (!/^(0|[1-9][0-9]*)$/.test(result)) throw new Error("Invalid Team revision");
  return result;
}
function generation(value: unknown): string {
  const result = text(value);
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(result)) throw new Error("Invalid Team generation");
  return result;
}

export function parseTeamGraphVersion(raw: unknown): TeamGraphVersion {
  const row = object(raw);
  return {
    graph_id: text(row.graph_id), node_id: text(row.node_id), revision: counter(row.revision),
    generation_uuid: generation(row.generation_uuid), skill_node_ids: strings(row.skill_node_ids),
    reference: text(row.reference),
  };
}

/** Constructive whitelist shared by BFF and browser; no static/managed composition. */
export function parseManagedTeamTree(raw: unknown): ManagedTeamTreeSnapshot {
  const row = object(raw);
  if (row.schema !== "oc.team-tree/2" || row.source !== "accepted-graph" || row.readiness !== "read-only-metadata") {
    throw new Error("Unsupported accepted Team snapshot");
  }
  const v = object(row.view);
  const view = {
    actor_id: text(v.actor_id), tenant_id: text(v.tenant_id), authority_revision: text(v.authority_revision),
    graph_id: text(v.graph_id), revision: counter(v.revision), generation_uuid: generation(v.generation_uuid),
  };
  const identities = list(row.identities).map((rawIdentity) => {
    const identity = object(rawIdentity);
    if (identity.profile_id !== undefined && identity.role_id !== undefined) throw new Error("Conflicting Team business identity");
    return { ref: text(identity.ref), node_id: text(identity.node_id),
      ...(identity.profile_id === undefined ? {} : { profile_id: text(identity.profile_id) }),
      ...(identity.role_id === undefined ? {} : { role_id: text(identity.role_id) }) };
  });
  const idByRef = new Map(identities.map((identity) => [identity.ref, identity.node_id]));
  if (idByRef.size !== identities.length || new Set(identities.map((identity) => identity.node_id)).size !== identities.length) {
    throw new Error("Duplicate accepted Team identity");
  }
  for (const identity of identities) {
    const parts = identity.ref.split(":");
    const decode = (value: string): string => new TextDecoder("utf-8", { fatal: true }).decode(
      Uint8Array.from(atob(value.replace(/-/g, "+").replace(/_/g, "/")), (item) => item.charCodeAt(0)),
    );
    if (parts.length !== 5 || parts[0] !== "ctxg" || parts[1] !== "v1" || parts[3] !== view.generation_uuid
        || decode(parts[2]!) !== view.graph_id || decode(parts[4]!) !== identity.node_id) throw new Error("Invalid accepted Team reference");
  }
  const c = object(row.catalog);
  const app = object(c.application);
  if (c.schema !== "contexture.node-catalog/v1" || app.mode !== "disclosure-only" || app.view !== "model"
      || app.detail !== "summary" || app.execution_bound !== false || app.locale !== null) {
    throw new Error("Unsupported accepted Team catalog");
  }
  const nodes: ContextureNodeDescriptorV1[] = list(c.nodes).map((rawNode) => {
    const node = object(rawNode);
    const kind = node.kind;
    if (kind !== "role" && kind !== "skill" && kind !== "tool") throw new Error("Invalid Team node kind");
    if (node.plane !== "model" || node.presentation !== null || node.role !== null || node.skill !== null || node.tool !== null
        || Object.keys(object(node.extensions)).length) throw new Error("Unsupported Team disclosure");
    if (!Number.isSafeInteger(node.ordinal) || typeof node.ordinal !== "number" || node.ordinal < 0) throw new Error("Invalid Team ordinal");
    const members: ContextureMemberDescriptorV1[] = list(node.members).map((rawMember): ContextureMemberDescriptorV1 => {
      const member = object(rawMember);
      const memberKind = member.kind;
      const slot = member.slot;
      if (memberKind !== "role" && memberKind !== "skill" && memberKind !== "tool") throw new Error("Invalid Team member kind");
      if (slot !== "pre_process" && slot !== "child" && slot !== "post_process" && slot !== "skill" && slot !== "tool") throw new Error("Invalid Team slot");
      if ((memberKind === "skill") !== (slot === "skill") || (memberKind === "tool") !== (slot === "tool")) throw new Error("Invalid Team kind/slot");
      return { ref: text(member.ref), kind: memberKind, slot };
    });
    return {
      ref: text(node.ref), name: text(node.name), description: text(node.description, false), kind,
      plane: "model", presentation: null, parent_ref: node.parent_ref === null ? null : text(node.parent_ref),
      ordinal: node.ordinal, members, uses: strings(node.uses), dependents: strings(node.dependents),
      role: null, skill: null, tool: null, extensions: {},
    };
  });
  const byRef = new Map(nodes.map((node) => [node.ref, node]));
  if (!nodes.length || byRef.size !== nodes.length || nodes.length !== identities.length
      || nodes.some((node) => !idByRef.has(node.ref))) throw new Error("Incomplete accepted Team catalog");
  const root_ref = text(row.root_ref);
  const roots = strings(c.roots);
  if (roots.length !== 1 || roots[0] !== root_ref || byRef.get(root_ref)?.kind !== "role") throw new Error("Invalid accepted Team root");
  const seen = new Set<string>();
  const visit = (ref: string, parent: string | null, ordinal: number): void => {
    const node = byRef.get(ref);
    if (!node || seen.has(ref) || node.parent_ref !== parent || node.ordinal !== ordinal) throw new Error("Invalid accepted Team tree");
    seen.add(ref);
    node.members.forEach((member, index) => {
      if (byRef.get(member.ref)?.kind !== member.kind || node.kind !== "role") throw new Error("Invalid accepted Team member");
      visit(member.ref, ref, index);
    });
    for (const target of node.uses) {
      if (!byRef.get(target)?.dependents.includes(ref)) throw new Error("Invalid accepted Team dependency");
    }
    for (const target of node.dependents) {
      if (!byRef.get(target)?.uses.includes(ref)) throw new Error("Invalid accepted Team dependent");
    }
  };
  visit(root_ref, null, 0);
  if (seen.size !== nodes.length) throw new Error("Partial accepted Team tree");
  const counts = { role: 0, skill: 0, tool: 0 };
  nodes.forEach((node) => { counts[node.kind] += 1; });
  const wireCounts = object(c.counts);
  if (Object.entries(counts).some(([kind, count]) => wireCounts[kind] !== count)) throw new Error("Invalid Team counts");
  const roster = list(row.roster).map((rawProfile): ManagedTeamTreeProfile => {
    const profile = object(rawProfile);
    const graph_version = parseTeamGraphVersion(profile.graph_version);
    const ref = graph_version.reference;
    const node = byRef.get(ref);
    if (graph_version.graph_id !== view.graph_id || graph_version.revision !== view.revision
        || graph_version.generation_uuid !== view.generation_uuid || idByRef.get(ref) !== graph_version.node_id || node?.kind !== "role" || ref === root_ref) {
      throw new Error("Mixed accepted Team version");
    }
    const skills = node.members.filter((member) => member.kind === "skill").map((member) => idByRef.get(member.ref));
    if (skills.length !== graph_version.skill_node_ids.length || skills.some((id) => !graph_version.skill_node_ids.includes(id ?? ""))) throw new Error("Partial accepted Profile");
    if (profile.assignable !== false) throw new Error("Managed metadata does not prove installed worker capability");
    const executionProfile = profile.execution_profile === undefined ? true : flag(profile.execution_profile);
    const orchestrator = executionProfile && node.members.some((member) => member.kind === "skill" && byRef.get(member.ref)?.name === "kanban-orchestrator");
    if (profile.is_orchestrator !== orchestrator || profile.description !== node.description) throw new Error("Accepted Profile/card metadata mismatch");
    const hand = text(profile.hand, executionProfile);
    if (!executionProfile && (hand || profile.is_orchestrator)) throw new Error("Business Role cannot assert execution");
    return {
      name: text(profile.name), division: text(profile.division, false), hand,
      ...(profile.title === undefined ? {} : { title: text(profile.title) }),
      ...(profile.origin === undefined ? {} : { origin: text(profile.origin) }),
      ...(profile.execution_profile === undefined ? {} : { execution_profile: executionProfile }),
      ...(profile.project === undefined ? {} : { project: text(profile.project) }),
      description: text(profile.description, false), is_orchestrator: flag(profile.is_orchestrator),
      assignable: false, graph_version,
    };
  });
  if (new Set(roster.map((profile) => profile.name)).size !== roster.length
      || new Set(roster.map((profile) => profile.graph_version.node_id)).size !== roster.length) throw new Error("Duplicate accepted Profile");
  const profileIdentities = identities.filter((identity) => identity.profile_id !== undefined || identity.role_id !== undefined);
  if (profileIdentities.length !== roster.length || profileIdentities.some((identity) =>
    !roster.some((profile) => profile.name === (identity.profile_id ?? identity.role_id)
      && profile.graph_version.reference === identity.ref
      && (identity.role_id === undefined || profile.execution_profile === false)))) {
    throw new Error("Incomplete accepted Profile roster");
  }
  if (!Number.isFinite(Date.parse(text(row.observed_at)))) throw new Error("Invalid Team observation");
  return {
    schema: "oc.team-tree/2", source: "accepted-graph", readiness: "read-only-metadata",
    content_digest: text(row.content_digest), observed_at: text(row.observed_at), view, root_ref, identities, roster,
    catalog: {
      schema: "contexture.node-catalog/v1", content_digest: text(c.content_digest),
      application: { name: text(app.name), mode: "disclosure-only", view: "model", detail: "summary", locale: null, execution_bound: false },
      roots, counts, nodes,
    },
  };
}

/** A member a pending add_profile draft would add (「培养中」); computed, never stored. */
export interface TeamCandidateMember {
  readonly name: string;
  readonly description: string;
  readonly hand: string;
  readonly project: string;
  readonly group: "培养中";
  readonly status: "candidate";
  readonly draft_id: string;
  /** Human review title of the proposal; distinct from this member's title. */
  readonly draft_title: string;
  readonly title: string;
  readonly created_at: string | null;
  readonly execution_profile?: boolean;
  readonly assignable?: false;
}

/** GET /v1/team/roster: members plus candidates (only for a person who decides drafts). */
export interface TeamRoster {
  readonly count: number;
  readonly roles: readonly Readonly<Record<string, unknown>>[];
  readonly candidates?: readonly TeamCandidateMember[];
  readonly groups?: Readonly<Record<string, number>>;
}

export interface TeamMethodGraphVersion extends TeamGraphVersion {
  readonly definition_digest: string;
  readonly manifest_digest: string;
  readonly profile_digest?: string;
}

export interface TeamMethod {
  readonly ref: string;
  readonly node_id: string;
  readonly name: string;
  readonly kind: "role" | "skill";
  readonly description: string;
  readonly role: string;
  readonly role_ref: string;
  readonly origin: string;
  readonly graph_version: TeamMethodGraphVersion;
}

export interface TeamMethods {
  readonly schema: "oc.team-methods/1";
  readonly methods: readonly TeamMethod[];
  readonly count: number;
  readonly truncated: boolean;
}

export interface TeamMethodRead extends TeamMethod {
  readonly content: string;
  readonly bytes: number;
  readonly total_bytes: number;
  readonly truncated: boolean;
  readonly text_only?: boolean;
}

function digest(value: unknown): string {
  const result = text(value);
  if (!/^sha256:[0-9a-f]{64}$/.test(result)) throw new Error("Invalid Team method digest");
  return result;
}

export function parseTeamMethod(raw: unknown): TeamMethod {
  const row = object(raw);
  const rawVersion = object(row.graph_version);
  const version = parseTeamGraphVersion(rawVersion);
  const ref = text(row.ref);
  const node_id = text(row.node_id);
  if ((row.kind !== "role" && row.kind !== "skill") || ref !== version.reference || node_id !== version.node_id) {
    throw new Error("Invalid Team method identity");
  }
  const encode = (value: string): string => {
    const bytes = new TextEncoder().encode(value);
    return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  };
  if (ref !== `ctxg:v1:${encode(version.graph_id)}:${version.generation_uuid}:${encode(node_id)}`) throw new Error("Invalid Team method reference");
  const graph_version: TeamMethodGraphVersion = {
    ...version, definition_digest: digest(rawVersion.definition_digest), manifest_digest: digest(rawVersion.manifest_digest),
    ...(rawVersion.profile_digest === undefined ? {} : { profile_digest: digest(rawVersion.profile_digest) }),
  };
  return {
    ref, node_id, kind: row.kind, name: text(row.name), description: text(row.description, false),
    role: text(row.role), role_ref: text(row.role_ref), origin: text(row.origin), graph_version,
  };
}

export function parseTeamMethods(raw: unknown): TeamMethods {
  const row = object(raw);
  if (row.schema !== "oc.team-methods/1") throw new Error("Unsupported Team methods");
  const methods = list(row.methods).map(parseTeamMethod);
  if (row.count !== methods.length || new Set(methods.map((method) => method.ref)).size !== methods.length) throw new Error("Invalid Team method count");
  return { schema: "oc.team-methods/1", methods, count: methods.length, truncated: flag(row.truncated) };
}

export function parseTeamMethodRead(raw: unknown): TeamMethodRead {
  const row = object(raw);
  const method = parseTeamMethod(row);
  const content = text(row.content, false);
  const bytes = new TextEncoder().encode(content).byteLength;
  if (row.bytes !== bytes || !Number.isSafeInteger(row.total_bytes) || typeof row.total_bytes !== "number"
      || row.total_bytes < bytes || flag(row.truncated) !== (row.total_bytes > bytes)) throw new Error("Invalid Team method byte budget");
  return { ...method, content, bytes, total_bytes: row.total_bytes, truncated: flag(row.truncated),
    ...(row.text_only === undefined ? {} : { text_only: flag(row.text_only) }) };
}
