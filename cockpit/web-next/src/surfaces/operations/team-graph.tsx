import { useEffect, useMemo, useRef, useState } from "react";
import type { Core, ElementDefinition, LayoutOptions } from "cytoscape";
import type { McpRoleMap, RoleMapMember, RoleMapRole } from "@oc/contract/role-map";

export type TeamGraphKind = "team" | "role" | "skill" | "tool";

export interface TeamGraphNode {
  readonly id: string;
  readonly ref: string;
  readonly label: string;
  readonly kind: TeamGraphKind;
  readonly description: string;
  readonly uses: readonly string[];
  readonly objectRef?: string;
}

export interface TeamGraphModel {
  readonly nodes: readonly TeamGraphNode[];
  readonly edges: readonly { id: string; source: string; target: string }[];
}

function roleId(ref: string): string { return `role:${encodeURIComponent(ref)}`; }
function memberId(member: RoleMapMember): string { return `${member.kind}:${encodeURIComponent(member.name)}`; }

export function buildTeamGraph(value: McpRoleMap): TeamGraphModel {
  const runtime = value.surfaces.find((surface) => surface.id === "runtime") ?? value.surfaces[0];
  const nodes = new Map<string, TeamGraphNode>();
  const edges = new Map<string, { id: string; source: string; target: string }>();
  const root: TeamGraphNode = { id: "team-root", ref: "team", label: "Team", kind: "team", description: "组织能力根", uses: [] };
  nodes.set(root.id, root);
  const visit = (role: RoleMapRole, parent: string) => {
    const id = roleId(role.ref);
    nodes.set(id, { id, ref: role.ref, label: role.name, kind: "role", description: role.description, uses: role.uses, objectRef: `role:${role.name}` });
    edges.set(`${parent}->${id}`, { id: `${parent}->${id}`, source: parent, target: id });
    for (const member of [...role.skills, ...role.tools]) {
      const memberKey = memberId(member);
      if (!nodes.has(memberKey)) nodes.set(memberKey, { id: memberKey, ref: member.ref, label: member.name, kind: member.kind, description: member.description, uses: member.uses });
      edges.set(`${id}->${memberKey}`, { id: `${id}->${memberKey}`, source: id, target: memberKey });
    }
    for (const child of role.roles) visit(child, id);
  };
  for (const role of runtime?.roots ?? []) visit(role, root.id);
  return { nodes: [...nodes.values()], edges: [...edges.values()] };
}

function safeViewport(): { zoom: number; pan: { x: number; y: number } } | null {
  try {
    const value = JSON.parse(sessionStorage.getItem("oc.m8.team.viewport") ?? "null") as { zoom?: unknown; pan?: { x?: unknown; y?: unknown } } | null;
    return value && typeof value.zoom === "number" && typeof value.pan?.x === "number" && typeof value.pan.y === "number"
      ? { zoom: value.zoom, pan: { x: value.pan.x, y: value.pan.y } } : null;
  } catch { return null; }
}

export function TeamGraphCanvas({ model, visibleIds, selectedId, onSelect }: {
  readonly model: TeamGraphModel;
  readonly visibleIds: ReadonlySet<string>;
  readonly selectedId: string;
  readonly onSelect: (id: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const selectRef = useRef(onSelect);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  useEffect(() => { selectRef.current = onSelect; }, [onSelect]);
  const elements = useMemo<ElementDefinition[]>(() => [
    ...model.nodes.filter((node) => visibleIds.has(node.id)).map((node) => ({ data: { id: node.id, label: node.label, kind: node.kind } })),
    ...model.edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target)).map((edge) => ({ data: edge })),
  ], [model, visibleIds]);

  useEffect(() => {
    let active = true; let graph: Core | null = null; let resizeObserver: ResizeObserver | null = null; setState("loading");
    void Promise.all([import("cytoscape"), import("cytoscape-dagre")]).then(([cyModule, dagreModule]) => {
      if (!active || !host.current) return;
      const cytoscape = cyModule.default;
      cytoscape.use(dagreModule.default as never);
      graph = cytoscape({
        container: host.current,
        elements,
        minZoom: 0.25,
        maxZoom: 2.2,
        layout: { name: "dagre", rankDir: "LR", nodeSep: 28, rankSep: 68, padding: 30 } as LayoutOptions,
        style: [
          { selector: "node", style: { "background-color": "#eef3f4", "border-color": "#0c6871", "border-width": 1, color: "#18262d", label: "data(label)", "font-family": "Red Hat Mono", "font-size": 9, "text-valign": "bottom", "text-margin-y": 7, width: 26, height: 26 } },
          { selector: 'node[kind = "team"]', style: { "background-color": "#0c6871", "border-color": "#0c6871", color: "#0c6871", shape: "diamond", width: 42, height: 42 } },
          { selector: 'node[kind = "role"]', style: { "background-color": "#d5e5e7", shape: "round-rectangle", width: 34, height: 24 } },
          { selector: 'node[kind = "skill"]', style: { "background-color": "#e5b75e", "border-color": "#a76a00", shape: "hexagon" } },
          { selector: 'node[kind = "tool"]', style: { "background-color": "#dbe0e3", "border-color": "#65737b", shape: "rectangle" } },
          { selector: "edge", style: { width: 1, "line-color": "#9eafb5", "target-arrow-color": "#9eafb5", "target-arrow-shape": "triangle", "curve-style": "taxi", "taxi-direction": "rightward" } },
          { selector: ":selected", style: { "border-width": 4, "border-color": "#c77700", "overlay-opacity": 0 } },
        ],
      });
      graph.on("tap", "node", (event) => selectRef.current(String(event.target.id())));
      let timer = 0;
      graph.on("viewport", () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => { if (graph) sessionStorage.setItem("oc.m8.team.viewport", JSON.stringify({ zoom: graph.zoom(), pan: graph.pan() })); }, 120);
      });
      const viewport = safeViewport();
      if (viewport) { graph.zoom(viewport.zoom); graph.pan(viewport.pan); }
      const chosen = graph.getElementById(selectedId); if (chosen.length) chosen.select();
      resizeObserver = new ResizeObserver(() => graph?.resize());
      resizeObserver.observe(host.current);
      setState("ready");
    }).catch(() => { if (active) setState("error"); });
    return () => { active = false; resizeObserver?.disconnect(); graph?.destroy(); };
  }, [elements, selectedId]);

  return <div className="oc-m8-graph-frame" data-state={state}>
    <div ref={host} className="oc-m8-graph-canvas" role="img" aria-label={`Team 能力图，${visibleIds.size} 个可见节点`} />
    {state !== "ready" ? <p role={state === "error" ? "alert" : "status"}>{state === "error" ? "图形引擎没有载入；可访问索引仍可完整操作。" : "正在按路由载入图形引擎…"}</p> : null}
  </div>;
}
