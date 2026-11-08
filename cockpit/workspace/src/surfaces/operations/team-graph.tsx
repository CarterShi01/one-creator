import { useEffect, useMemo, useRef, useState } from "react";
import type { Core, ElementDefinition, LayoutOptions } from "cytoscape";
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

export interface TeamGraphProjection {
  readonly nodes: readonly TeamGraphNode[];
  readonly edges: readonly TeamGraphEdge[];
  readonly visibleIds: ReadonlySet<string>;
  readonly focusedIds: ReadonlySet<string>;
  readonly hitIds: ReadonlySet<string>;
  readonly queryActive: boolean;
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

  const rosterRows = value.schema === "oc.team-tree/1" ? value.roster : managed?.roster ?? portal?.roster ?? [];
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
      const id = memberId(member);
      const existing = compiled.get(id);
      const instructions = catalogInstructions(member);
      const inputSchema = member.tool?.input_schema;
      const readOnly = member.tool?.read_only;
      bindings += 1;
      if (member.kind === "skill") { uniqueSkills.add(member.name); skillInstances += 1; }
      else { uniqueTools.add(member.name); toolInstances += 1; }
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

  const visit = (role: ContextureNodeDescriptorV1, parentId: string): void => {
    const id = nodeId(role.ref);
    const portalRole = roster.get(managed ? role.ref : role.name);
    const members = compileMembers(role);
    const children = catalogChildren(catalog, role.ref, { kind: "role" });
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

  for (const role of catalogChildren(catalog, sourceRoot.ref, { kind: "role" })) visit(role, rootBase.id);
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

function addAncestors(model: TeamGraphModel, target: Set<string>, id: string): void {
  for (const parentId of model.byId.get(id)?.parentIds ?? []) {
    if (!target.has(parentId)) {
      target.add(parentId);
      addAncestors(model, target, parentId);
    }
  }
}

export function projectTeamGraph(model: TeamGraphModel, query: string, selectedId: string): TeamGraphProjection {
  const q = query.trim().toLocaleLowerCase();
  const hitIds = new Set(model.nodes.filter((node) => !q || node.searchText.includes(q)).map((node) => node.id));
  const visibleIds = new Set<string>();
  if (!q) {
    for (const node of model.nodes) visibleIds.add(node.id);
  } else {
    for (const id of hitIds) {
      visibleIds.add(id);
      addAncestors(model, visibleIds, id);
      const node = model.byId.get(id);
      if (node?.kind === "role") for (const childId of node.childIds) visibleIds.add(childId);
    }
  }
  visibleIds.add(model.rootId);

  const focusedIds = new Set<string>();
  if (selectedId && selectedId !== model.rootId && model.byId.has(selectedId)) {
    focusedIds.add(selectedId);
    focusedIds.add(model.rootId);
    addAncestors(model, focusedIds, selectedId);
    const selected = model.byId.get(selectedId)!;
    for (const id of [...selected.parentIds, ...selected.childIds]) focusedIds.add(id);
    for (const edge of model.edges) {
      if (edge.source === selectedId) focusedIds.add(edge.target);
      if (edge.target === selectedId) focusedIds.add(edge.source);
    }
  }
  const nodes = model.nodes.filter((node) => visibleIds.has(node.id));
  const edges = model.edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target));
  return { nodes, edges, visibleIds, focusedIds, hitIds, queryActive: Boolean(q) };
}

function safeViewport(): { zoom: number; pan: { x: number; y: number } } | null {
  try {
    const value = JSON.parse(sessionStorage.getItem("oc.m8.team.viewport") ?? "null") as { zoom?: unknown; pan?: { x?: unknown; y?: unknown } } | null;
    return value && typeof value.zoom === "number" && typeof value.pan?.x === "number" && typeof value.pan.y === "number"
      ? { zoom: value.zoom, pan: { x: value.pan.x, y: value.pan.y } } : null;
  } catch { return null; }
}

export function TeamGraphCanvas({ model, projection, selectedId, onSelect }: {
  readonly model: TeamGraphModel;
  readonly projection: TeamGraphProjection;
  readonly selectedId: string;
  readonly onSelect: (id: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const graphRef = useRef<Core | null>(null);
  const selectRef = useRef(onSelect);
  const modelRef = useRef(model);
  const generation = useRef(0);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [hover, setHover] = useState("");
  useEffect(() => { selectRef.current = onSelect; }, [onSelect]);
  useEffect(() => { modelRef.current = model; }, [model]);

  const elements = useMemo<ElementDefinition[]>(() => [
    ...projection.nodes.map((node) => ({ data: { id: node.id, label: node.kind === "role" && node.portalRole ? `${node.label}\n${node.portalRole.division}` : node.label, kind: node.kind, focus: projection.focusedIds.has(node.id) ? "yes" : "no", dimmed: projection.focusedIds.size > 0 && !projection.focusedIds.has(node.id) ? "yes" : "no", hit: projection.hitIds.has(node.id) ? "yes" : "no" } })),
    ...projection.edges.map((edge) => ({ data: { ...edge, dimmed: projection.focusedIds.size > 0 && (!projection.focusedIds.has(edge.source) || !projection.focusedIds.has(edge.target)) ? "yes" : "no" } })),
  ], [projection]);
  const topology = useMemo(() => elements.map((element) => String(element.data.id)).sort().join("|"), [elements]);

  useEffect(() => {
    const token = ++generation.current;
    let resizeObserver: ResizeObserver | null = null;
    setState("loading");
    void Promise.all([import("cytoscape"), import("cytoscape-dagre")]).then(([cyModule, dagreModule]) => {
      if (token !== generation.current || !host.current) return;
      const cytoscape = cyModule.default;
      cytoscape.use(dagreModule.default as never);
      const graph = cytoscape({
        container: host.current,
        elements,
        minZoom: 0.22,
        maxZoom: 2.2,
        layout: projection.nodes.length > 600
          ? { name: "breadthfirst", directed: true, spacingFactor: .82, padding: 36 } as LayoutOptions
          : { name: "dagre", rankDir: "LR", nodeSep: 28, rankSep: 76, padding: 36 } as LayoutOptions,
        style: [
          { selector: "node", style: { "background-color": "#edf3f5", "border-color": "#6b7e88", "border-width": 1, color: "#17252c", label: "data(label)", "font-family": "Red Hat Mono", "font-size": 10, "font-weight": "bold", "text-valign": "center", "text-halign": "center", "text-wrap": "wrap", "text-max-width": "116px", width: 120, height: 38, padding: "6px", "transition-property": "opacity,border-width,border-color", "transition-duration": 120 } },
          { selector: 'node[kind = "team"]', style: { "background-color": "#0b6973", "border-color": "#0b6973", color: "#ffffff", shape: "diamond", width: 76, height: 76 } },
          { selector: 'node[kind = "role"]', style: { "background-color": "#dcebf0", "border-color": "#3d7488", shape: "round-rectangle", width: 132, height: 44 } },
          { selector: 'node[dimmed = "yes"]', style: { opacity: 0.22 } },
          { selector: 'node[hit = "yes"]', style: { "overlay-color": "#d68b25", "overlay-opacity": 0.13, "overlay-padding": 5 } },
          { selector: "edge", style: { width: 1, "line-color": "#9aabb2", "target-arrow-color": "#9aabb2", "target-arrow-shape": "triangle", "curve-style": "taxi", "taxi-direction": "rightward", "transition-property": "opacity", "transition-duration": 120 } },
          { selector: 'edge[dimmed = "yes"]', style: { opacity: 0.14 } },
          { selector: ":selected", style: { "border-width": 4, "border-color": "#c87512", "overlay-opacity": 0 } },
        ],
      });
      graphRef.current = graph;
      graph.on("tap", "node", (event) => selectRef.current(String(event.target.id())));
      graph.on("mouseover", "node", (event) => {
        const node = modelRef.current.byId.get(String(event.target.id()));
        setHover(node ? `${node.kind.toUpperCase()} · ${node.label}${node.kind === "role" ? ` · ${node.members.length} 项能力` : ""}` : "");
      });
      graph.on("mouseout", "node", () => setHover(""));
      let timer = 0;
      graph.on("viewport", () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => sessionStorage.setItem("oc.m8.team.viewport", JSON.stringify({ zoom: graph.zoom(), pan: graph.pan() })), 120);
      });
      const viewport = safeViewport();
      if (projection.queryActive) graph.fit(undefined, 42);
      else if (viewport) { graph.zoom(viewport.zoom); graph.pan(viewport.pan); }
      else { const root = graph.getElementById(model.rootId); graph.zoom(.72); if (root.length) graph.center(root); }
      const chosen = graph.getElementById(selectedId); if (chosen.length) chosen.select();
      resizeObserver = new ResizeObserver(() => graph.resize());
      resizeObserver.observe(host.current);
      setState("ready");
    }).catch(() => { if (token === generation.current) setState("error"); });
    return () => {
      generation.current += 1;
      resizeObserver?.disconnect();
      graphRef.current?.destroy();
      graphRef.current = null;
    };
    // Rebuild only when visible graph topology changes; selection updates below preserve the viewport.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [topology]);

  useEffect(() => {
    const graph = graphRef.current;
    if (!graph) return;
    graph.batch(() => {
      for (const element of elements) {
        const current = graph.getElementById(String(element.data.id));
        if (current.length) current.data(element.data);
      }
      graph.elements().unselect();
      const selected = graph.getElementById(selectedId);
      if (selected.length) selected.select();
    });
  }, [elements, selectedId]);

  return <div className="oc-m8-graph-frame" data-state={state}>
    <div ref={host} className="oc-m8-graph-canvas" role="img" aria-label={`Team 能力图，${projection.visibleIds.size} 个可见节点`} />
    <div className="oc-m8-graph-controls" aria-label="图谱视图控制">
      <button type="button" onClick={() => { const graph = graphRef.current; const node = graph?.getElementById(selectedId); if (graph && node?.length) graph.animate({ center: { eles: node }, zoom: Math.max(graph.zoom(), .82) }, { duration: 220 }); }}>定位当前</button>
      <button type="button" onClick={() => graphRef.current?.fit(undefined, 38)}>查看全景</button>
      <button type="button" onClick={() => { const graph = graphRef.current; const root = graph?.getElementById(model.rootId); if (graph && root?.length) graph.animate({ center: { eles: root }, zoom: .72 }, { duration: 220 }); }}>返回 Team</button>
    </div>
    {hover ? <output className="oc-m8-graph-hover">{hover}</output> : null}
    {state !== "ready" ? <p role={state === "error" ? "alert" : "status"}>{state === "error" ? "图形引擎没有载入；键盘节点索引仍可完整操作。" : "正在按路由载入图形引擎…"}</p> : null}
  </div>;
}
