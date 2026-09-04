import { useEffect, useMemo, useRef, useState } from "react";
import type { Core, ElementDefinition, LayoutOptions } from "cytoscape";
import type { TeamPortal, TeamResource, TeamRole } from "@oc/contract/cockpit";
import type { McpRoleMap, RoleMapMember, RoleMapRole } from "@oc/contract/role-map";

export type TeamGraphKind = "team" | "role" | "skill" | "tool";
export type TeamGraphLayer = "all" | "skill" | "tool";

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
  readonly instances: number;
  readonly searchText: string;
  readonly readOnly?: boolean;
  readonly portalRole?: TeamRole;
  readonly portalResource?: TeamResource;
  readonly objectRef?: string;
}

export interface TeamGraphEdge {
  readonly id: string;
  readonly source: string;
  readonly target: string;
  readonly kind: "role" | "capability";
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
    readonly skillInstances: number;
    readonly toolInstances: number;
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
function memberId(member: RoleMapMember): string { return `${member.kind}:${encodeURIComponent(member.name)}`; }
function unique(values: readonly string[]): string[] { return [...new Set(values.filter(Boolean))]; }
function sourceLabels(value: { readonly sources?: readonly { readonly key: string; readonly owner: string; readonly source: string }[] }): string[] {
  return (value.sources ?? []).map((source) => `${source.key} · ${source.owner} · ${source.source}`);
}
function allRoles(roles: readonly RoleMapRole[]): RoleMapRole[] {
  return roles.flatMap((role) => [role, ...allRoles(role.roles)]);
}
function searchable(node: Omit<TeamGraphNode, "searchText">, extra: readonly string[] = []): string {
  return [node.label, node.ref, node.description, node.instructions, ...node.uses, ...node.refs, ...node.sources, ...extra].join(" ").toLocaleLowerCase();
}

export function buildTeamGraph(value: McpRoleMap, portal: TeamPortal): TeamGraphModel | null {
  const runtime = value.surfaces.find((surface) => surface.id === "runtime");
  const sourceRoot = allRoles(runtime?.roots ?? []).find((role) => role.ref === "team");
  if (!sourceRoot) return null;

  const roster = new Map(portal.roster.map((role) => [role.name, role]));
  const resources = new Map(portal.resources.map((resource) => [`${resource.kind === "skill" ? "skill" : "tool"}:${resource.name}`, resource]));
  const nodes = new Map<string, TeamGraphNode>();
  const edges = new Map<string, TeamGraphEdge>();
  const rootBase: Omit<TeamGraphNode, "searchText"> = {
    id: "team-root", ref: sourceRoot.ref, label: sourceRoot.name || "Team", kind: "team",
    description: sourceRoot.description || "组织能力根", instructions: sourceRoot.instructions,
    uses: sourceRoot.uses, refs: [sourceRoot.ref], sources: sourceLabels(sourceRoot), parentIds: [], childIds: [], instances: 1,
  };
  nodes.set(rootBase.id, { ...rootBase, searchText: searchable(rootBase) });

  const visit = (role: RoleMapRole, parentId: string): void => {
    const id = roleId(role.ref);
    const portalRole = roster.get(role.name);
    const base: Omit<TeamGraphNode, "searchText"> = {
      id, ref: role.ref, label: role.name, kind: "role", description: role.description,
      instructions: role.instructions, uses: role.uses, refs: [role.ref], sources: sourceLabels(role),
      parentIds: [parentId], childIds: [...role.roles.map((child) => roleId(child.ref)), ...role.skills.map(memberId), ...role.tools.map(memberId)],
      instances: 1, ...(portalRole ? { portalRole, objectRef: `role:${role.name}` } : {}),
    };
    nodes.set(id, { ...base, searchText: searchable(base, portalRole ? [portalRole.division, portalRole.hand, portalRole.project ?? ""] : []) });
    edges.set(`${parentId}->${id}`, { id: `${parentId}->${id}`, source: parentId, target: id, kind: "role" });

    for (const member of [...role.skills, ...role.tools]) {
      const memberKey = memberId(member);
      const portalResource = resources.get(`${member.kind}:${member.name}`) ?? portal.resources.find((resource) => resource.name === member.name);
      const existing = nodes.get(memberKey);
      if (!existing) {
        const memberBase: Omit<TeamGraphNode, "searchText"> = {
          id: memberKey, ref: member.ref, label: member.name, kind: member.kind,
          description: member.description, instructions: "", uses: member.uses, refs: [member.ref], sources: sourceLabels(member),
          parentIds: [id], childIds: [], instances: 1,
          ...(member.kind === "tool" && member.read_only !== undefined ? { readOnly: member.read_only } : {}),
          ...(portalResource ? { portalResource, objectRef: `team-resource:${member.name}` } : {}),
        };
        nodes.set(memberKey, { ...memberBase, searchText: searchable(memberBase, portalResource ? [portalResource.kind, portalResource.division ?? "", ...portalResource.consumers] : []) });
      } else {
        const updated: Omit<TeamGraphNode, "searchText"> = {
          ...existing,
          uses: unique([...existing.uses, ...member.uses]),
          refs: unique([...existing.refs, member.ref]),
          sources: unique([...existing.sources, ...sourceLabels(member)]),
          parentIds: unique([...existing.parentIds, id]),
          instances: existing.instances + 1,
          ...(member.kind === "tool" ? { readOnly: existing.readOnly !== false && member.read_only !== false } : {}),
        };
        nodes.set(memberKey, { ...updated, searchText: searchable(updated, portalResource ? [portalResource.kind, portalResource.division ?? "", ...portalResource.consumers] : []) });
      }
      edges.set(`${id}->${memberKey}`, { id: `${id}->${memberKey}`, source: id, target: memberKey, kind: "capability" });
    }
    for (const child of role.roles) visit(child, id);
  };

  for (const role of sourceRoot.roles) visit(role, rootBase.id);
  const root = nodes.get(rootBase.id)!;
  const rootChildren = [...edges.values()].filter((edge) => edge.source === root.id).map((edge) => edge.target);
  const completeRoot = { ...root, childIds: rootChildren };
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
      uniqueSkills: rows.filter((node) => node.kind === "skill").length,
      uniqueTools: rows.filter((node) => node.kind === "tool").length,
      skillInstances: rows.filter((node) => node.kind === "skill").reduce((sum, node) => sum + node.instances, 0),
      toolInstances: rows.filter((node) => node.kind === "tool").reduce((sum, node) => sum + node.instances, 0),
      bindings: graphEdges.filter((edge) => edge.kind === "capability").length,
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

export function projectTeamGraph(model: TeamGraphModel, layer: TeamGraphLayer, query: string, selectedId: string): TeamGraphProjection {
  const q = query.trim().toLocaleLowerCase();
  const layerIds = new Set(model.nodes.filter((node) => node.kind === "team" || node.kind === "role" || layer === "all" || node.kind === layer).map((node) => node.id));
  const hitIds = new Set(model.nodes.filter((node) => layerIds.has(node.id) && (!q || node.searchText.includes(q))).map((node) => node.id));
  const visibleIds = new Set<string>();
  if (!q) {
    for (const id of layerIds) visibleIds.add(id);
  } else {
    for (const id of hitIds) {
      visibleIds.add(id);
      addAncestors(model, visibleIds, id);
      const node = model.byId.get(id);
      if (node?.kind === "role") for (const childId of node.childIds) if (layerIds.has(childId)) visibleIds.add(childId);
      if (node?.kind === "skill" || node?.kind === "tool") for (const ownerId of node.parentIds) { visibleIds.add(ownerId); addAncestors(model, visibleIds, ownerId); }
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
    ...projection.nodes.map((node) => ({ data: { id: node.id, label: node.kind === "role" && node.portalRole ? `${node.label}\n${node.portalRole.division}` : node.instances > 1 ? `${node.label}  ×${node.instances}` : node.label, kind: node.kind, reused: node.instances > 1 ? "yes" : "no", focus: projection.focusedIds.has(node.id) ? "yes" : "no", dimmed: projection.focusedIds.size > 0 && !projection.focusedIds.has(node.id) ? "yes" : "no", hit: projection.hitIds.has(node.id) ? "yes" : "no" } })),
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
          { selector: 'node[kind = "skill"]', style: { "background-color": "#deeddc", "border-color": "#4b7c50", shape: "round-hexagon", width: 110 } },
          { selector: 'node[kind = "tool"]', style: { "background-color": "#e9e2f1", "border-color": "#725a89", shape: "round-rectangle", width: 110 } },
          { selector: 'node[reused = "yes"]', style: { "border-width": 3, "border-color": "#b66b11" } },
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
        setHover(node ? `${node.kind.toUpperCase()} · ${node.label}${node.instances > 1 ? ` · ${node.instances} 个绑定实例` : ""}` : "");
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
