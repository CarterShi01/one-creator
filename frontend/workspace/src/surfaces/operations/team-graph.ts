import type { TeamPortal, TeamRole } from "@oc/contract/cockpit";
import {
  catalogByRef,
  catalogChildren,
  catalogInstructions,
  catalogSources,
  type ContextureNodeDescriptorV1,
  type McpRoleMap,
} from "@oc/contract/role-map";
import type { TeamTreeProfile, TeamTreeSnapshot } from "@oc/contract/team-tree";

export type TeamGraphKind = "team" | "role";

export interface TeamGraphMember {
  readonly id: string;
  readonly kind: "skill" | "mcp" | "tool";
  readonly name: string;
  readonly description: string;
  readonly instructions: string;
  readonly inputSchema?: Readonly<Record<string, unknown>>;
  readonly uses: readonly string[];
  readonly refs: readonly string[];
  readonly sources: readonly string[];
  readonly instances: number;
  readonly readOnly?: boolean;
  readonly objectRef?: string;
  readonly metadataOnly?: boolean;
}

export interface TeamGraphNode {
  readonly id: string;
  readonly ref: string;
  readonly label: string;
  readonly kind: TeamGraphKind;
  readonly description: string;
  readonly instructions: string;
  readonly uses: readonly string[];
  readonly refs: readonly string[];
  readonly sources: readonly string[];
  readonly parentIds: readonly string[];
  readonly childIds: readonly string[];
  readonly members: readonly TeamGraphMember[];
  readonly instances: number;
  readonly searchText: string;
  readonly portalRole?: TeamRole | TeamTreeProfile;
  readonly objectRef?: string;
}

export interface TeamGraphEdge {
  readonly id: string;
  readonly source: string;
  readonly target: string;
  readonly kind: "role";
}

export interface TeamGraphModel {
  readonly rootId: string;
  readonly nodes: readonly TeamGraphNode[];
  readonly edges: readonly TeamGraphEdge[];
  readonly byId: ReadonlyMap<string, TeamGraphNode>;
  readonly counts: {
    readonly roles: number;
    readonly uniqueSkills: number;
    readonly uniqueTools: number;
    readonly uniqueMcp: number;
    readonly skillInstances: number;
    readonly toolInstances: number;
    readonly mcpInstances: number;
    readonly bindings: number;
  };
}

function roleId(ref: string): string { return `role:${encodeURIComponent(ref)}`; }
function memberId(member: ContextureNodeDescriptorV1): string { return `${member.kind}:${encodeURIComponent(member.name)}`; }
function unique(values: readonly string[]): string[] { return [...new Set(values.filter(Boolean))]; }
function sourceLabels(value: ContextureNodeDescriptorV1): string[] {
  return catalogSources(value).map((source) => `${source.key} · ${source.owner} · ${source.source}`);
}
function searchable(node: Omit<TeamGraphNode, "searchText">, extra: readonly string[] = []): string {
  return [node.label, node.ref, node.description, node.instructions, ...node.uses, ...node.refs, ...node.sources, ...extra].join(" ").toLocaleLowerCase();
}

export function buildTeamGraph(value: McpRoleMap | TeamTreeSnapshot, portal?: TeamPortal): TeamGraphModel | null {
  const managed = value.schema === "oc.team-tree/2" ? value : null;
  const runtime = "surfaces" in value ? value.surfaces.find((surface) => surface.id === "runtime") : undefined;
  const catalog = managed?.catalog ?? runtime?.catalog;
  if (!catalog) return null;
  const sourceRoot = catalogByRef(catalog).get(managed?.root_ref ?? "team");
  if (!sourceRoot) return null;

  const rosterRows = managed?.roster ?? portal?.roster ?? [];
  const roster = new Map(rosterRows.map((role) => [
    managed && "graph_version" in role ? role.graph_version.reference : role.name, role,
  ]));
  const identityByRef = new Map(managed?.identities.map((identity) => [identity.ref, identity.node_id]) ?? []);
  const nodeId = (ref: string): string => managed
    ? `role:${encodeURIComponent(managed.view.graph_id)}:${encodeURIComponent(identityByRef.get(ref) ?? "")}`
    : roleId(ref);
  const nodes = new Map<string, TeamGraphNode>();
  const edges = new Map<string, TeamGraphEdge>();
  const rootBase: Omit<TeamGraphNode, "searchText"> = {
    id: managed ? nodeId(sourceRoot.ref) : "team-root", ref: sourceRoot.ref, label: sourceRoot.name || "Team", kind: "team",
    description: sourceRoot.description || "组织能力根", instructions: catalogInstructions(sourceRoot),
    uses: sourceRoot.uses, refs: [sourceRoot.ref], sources: sourceLabels(sourceRoot), parentIds: [], childIds: [], members: [], instances: 1,
  };
  nodes.set(rootBase.id, { ...rootBase, searchText: searchable(rootBase) });

  const uniqueSkills = new Set<string>();
  const uniqueTools = new Set<string>();
  const uniqueMcp = new Set<string>();
  let skillInstances = 0;
  let toolInstances = 0;
  let mcpInstances = 0;
  let bindings = 0;

  const compileMembers = (role: ContextureNodeDescriptorV1): TeamGraphMember[] => {
    const compiled = new Map<string, TeamGraphMember>();
    for (const member of catalogChildren(catalog, role.ref).filter((node): node is ContextureNodeDescriptorV1 & { readonly kind: "skill" | "tool" } => node.kind === "skill" || node.kind === "tool")) {
      const id = managed
        ? `${member.kind}:${encodeURIComponent(managed.view.graph_id)}:${encodeURIComponent(identityByRef.get(member.ref) ?? "")}`
        : memberId(member);
      const existing = compiled.get(id);
      const instructions = catalogInstructions(member);
      const inputSchema = member.tool?.input_schema;
      const readOnly = member.tool?.read_only;
      bindings += 1;
      if (member.kind === "skill") { uniqueSkills.add(managed ? member.ref : member.name); skillInstances += 1; }
      else { uniqueTools.add(managed ? member.ref : member.name); toolInstances += 1; }
      compiled.set(id, existing ? {
        ...existing,
        instructions: existing.instructions || instructions,
        ...(existing.inputSchema || !inputSchema ? {} : { inputSchema }),
        uses: unique([...existing.uses, ...member.uses]),
        refs: unique([...existing.refs, member.ref]),
        sources: unique([...existing.sources, ...sourceLabels(member)]),
        instances: existing.instances + 1,
        ...(member.kind === "tool" ? { readOnly: existing.readOnly !== false && readOnly !== false } : {}),
      } : {
        id,
        kind: member.kind,
        name: member.name,
        description: member.description,
        instructions,
        uses: member.uses,
        refs: [member.ref],
        sources: sourceLabels(member),
        instances: 1,
        ...(member.kind === "tool" && readOnly !== undefined ? { readOnly } : {}),
        ...(inputSchema ? { inputSchema } : {}),
        objectRef: managed ? member.ref : `${member.kind}:${member.name}`,
        ...(managed ? { metadataOnly: true } : {}),
      });
    }
    for (const resource of managed ? [] : portal?.resources ?? []) {
      if (resource.kind !== "mcp" || !resource.consumers.includes(role.name)) continue;
      const id = `mcp:${encodeURIComponent(resource.name)}`;
      uniqueMcp.add(resource.name);
      mcpInstances += 1;
      bindings += 1;
      compiled.set(id, {
        id,
        kind: "mcp",
        name: resource.name,
        description: resource.does ?? "未声明 MCP 服务说明",
        instructions: "",
        uses: [],
        refs: [`team-resource:${resource.name}`],
        sources: resource.source ? [resource.source] : [],
        instances: 1,
        objectRef: `team-resource:${resource.name}`,
      });
    }
    return [...compiled.values()];
  };

  const businessChildren = (role: ContextureNodeDescriptorV1): ContextureNodeDescriptorV1[] =>
    catalogChildren(catalog, role.ref, { kind: "role" }).flatMap((child) =>
      managed && !roster.has(child.ref) ? businessChildren(child) : [child]);

  const visit = (role: ContextureNodeDescriptorV1, parentId: string): void => {
    const id = nodeId(role.ref);
    const portalRole = roster.get(managed ? role.ref : role.name);
    const members = compileMembers(role);
    const children = businessChildren(role);
    const base: Omit<TeamGraphNode, "searchText"> = {
      id, ref: role.ref, label: role.name, kind: "role", description: role.description,
      instructions: catalogInstructions(role), uses: role.uses, refs: [role.ref], sources: sourceLabels(role),
      parentIds: [parentId], childIds: children.map((child) => nodeId(child.ref)), members,
      instances: 1, ...(portalRole ? { portalRole, objectRef: managed ? role.ref : `role:${role.name}` } : {}),
    };
    const memberSearch = members.flatMap((member) => [member.kind, member.name, member.description, member.instructions, ...member.uses, ...member.refs, ...member.sources]);
    nodes.set(id, { ...base, searchText: searchable(base, [...memberSearch, ...(portalRole ? [portalRole.division, portalRole.hand, portalRole.project ?? ""] : [])]) });
    edges.set(`${parentId}->${id}`, { id: `${parentId}->${id}`, source: parentId, target: id, kind: "role" });
    for (const child of children) visit(child, id);
  };

  for (const role of businessChildren(sourceRoot)) visit(role, rootBase.id);
  const root = nodes.get(rootBase.id)!;
  const rootChildren = [...edges.values()].filter((edge) => edge.source === root.id).map((edge) => edge.target);
  const aggregateMembers = new Map<string, TeamGraphMember>();
  for (const node of nodes.values()) for (const member of node.members) {
    const existing = aggregateMembers.get(member.id);
    aggregateMembers.set(member.id, existing ? {
      ...existing,
      refs: unique([...existing.refs, ...member.refs]),
      sources: unique([...existing.sources, ...member.sources]),
      instances: existing.instances + member.instances,
    } : member);
  }
  const completeRoot = { ...root, childIds: rootChildren, members: [...aggregateMembers.values()] };
  nodes.set(root.id, { ...completeRoot, searchText: searchable(completeRoot) });
  const rows = [...nodes.values()];
  const graphEdges = [...edges.values()];
  return {
    rootId: root.id,
    nodes: rows,
    edges: graphEdges,
    byId: new Map(rows.map((node) => [node.id, node])),
    counts: {
      roles: rows.filter((node) => node.kind === "role").length,
      uniqueSkills: uniqueSkills.size,
      uniqueTools: uniqueTools.size,
      uniqueMcp: uniqueMcp.size,
      skillInstances,
      toolInstances,
      mcpInstances,
      bindings,
    },
  };
}
