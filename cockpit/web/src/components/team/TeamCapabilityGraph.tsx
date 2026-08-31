import { Maximize2 } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { McpRoleMap, RoleMapMember, RoleMapRole } from "../../../../contract/role-map";
import type { TeamPortal, TeamRole } from "../../types";
import { useParam } from "../../url";
import type { Selection } from "./TeamPortalView";

type PanoramaKind = "team" | "role" | "skill" | "tool";
type Layer = "all" | "skill" | "tool";

interface PanoramaNode {
  id: string;
  kind: PanoramaKind;
  name: string;
  description: string;
  instructions: string;
  refs: string[];
  uses: string[];
  parentIds: string[];
  childIds: string[];
  members: RoleMapMember[];
  portalRole?: TeamRole;
  readOnly?: boolean;
  searchText: string;
}

interface PanoramaEdge {
  id: string;
  source: string;
  target: string;
  kind: "role" | "capability";
}

interface PanoramaModel {
  root: PanoramaNode;
  nodes: PanoramaNode[];
  edges: PanoramaEdge[];
  byId: Map<string, PanoramaNode>;
  counts: {
    roles: number;
    uniqueSkills: number;
    uniqueTools: number;
    skillInstances: number;
    toolInstances: number;
    bindings: number;
  };
}

interface GraphProjection {
  nodes: Array<{ data: Record<string, unknown> }>;
  edges: Array<{ data: Record<string, unknown> }>;
  visibleNodes: PanoramaNode[];
}

interface CyElement {
  length: number;
  data: (value?: unknown) => unknown;
}

interface CyInstance {
  destroy: () => void;
  batch: (fn: () => void) => void;
  getElementById: (id: string) => CyElement;
  on: (event: string, selector: string, handler: (event: { target: { id: () => string; data: (key: string) => string } }) => void) => void;
  fit: (elements?: unknown, padding?: number) => void;
  center: (elements?: unknown) => void;
  zoom: (level?: number) => number | void;
}

type CytoscapeFactory = (options: Record<string, unknown>) => CyInstance;

let libsPromise: Promise<CytoscapeFactory> | null = null;

function ensureCytoscape(): Promise<CytoscapeFactory> {
  if (!libsPromise) {
    libsPromise = (async () => {
      const [cyMod, dagreMod] = await Promise.all([import("cytoscape"), import("cytoscape-dagre")]);
      const cytoscape = (cyMod.default ?? cyMod) as unknown as CytoscapeFactory & {
        use: (extension: unknown) => void;
        __ocDagre?: boolean;
      };
      if (!cytoscape.__ocDagre) {
        cytoscape.use(dagreMod.default ?? dagreMod);
        cytoscape.__ocDagre = true;
      }
      return cytoscape;
    })().catch((error) => {
      libsPromise = null;
      throw error;
    });
  }
  return libsPromise;
}

function allRoles(roots: RoleMapRole[]): RoleMapRole[] {
  return roots.flatMap((role) => [role, ...allRoles(role.roles)]);
}

function findTeamRoot(value: McpRoleMap): RoleMapRole | undefined {
  const runtime = value.surfaces.find((surface) => surface.id === "runtime");
  return allRoles(runtime?.roots ?? []).find((role) => role.ref === "team");
}

function roleId(ref: string): string {
  return `role:${encodeURIComponent(ref)}`;
}

function capabilityId(kind: "skill" | "tool", name: string): string {
  return `capability:${kind}:${encodeURIComponent(name)}`;
}

/**
 * Compile the Contexture containment tree into one human panorama.
 *
 * Contexture deliberately builds an independent Skill/Tool instance below
 * every Role. For a human overview, identical `(kind, name)` members are
 * folded into one logical capability node and every owning Role points to it.
 * Exact refs remain on the node detail, so the projection reveals reuse
 * without pretending the compiled address tree itself was deduplicated.
 */
function buildModel(value: McpRoleMap, portal: TeamPortal): PanoramaModel | null {
  const sourceRoot = findTeamRoot(value);
  if (!sourceRoot) return null;

  const byId = new Map<string, PanoramaNode>();
  const edges: PanoramaEdge[] = [];
  const portalRoles = new Map(portal.roster.map((role) => [role.name, role]));
  const root: PanoramaNode = {
    id: "team-root",
    kind: "team",
    name: "Team",
    description: sourceRoot.description,
    instructions: sourceRoot.instructions,
    refs: [sourceRoot.ref],
    uses: sourceRoot.uses,
    parentIds: [],
    childIds: [],
    members: [],
    searchText: `team ${sourceRoot.description} ${sourceRoot.instructions}`.toLocaleLowerCase(),
  };
  byId.set(root.id, root);

  let skillInstances = 0;
  let toolInstances = 0;

  const addMember = (member: RoleMapMember, owner: PanoramaNode) => {
    const id = capabilityId(member.kind, member.name);
    let node = byId.get(id);
    if (!node) {
      node = {
        id,
        kind: member.kind,
        name: member.name,
        description: member.description,
        instructions: "",
        refs: [],
        uses: [],
        parentIds: [],
        childIds: [],
        members: [],
        readOnly: member.kind === "tool" ? member.read_only : undefined,
        searchText: "",
      };
      byId.set(id, node);
    }
    if (!node.refs.includes(member.ref)) node.refs.push(member.ref);
    if (!node.parentIds.includes(owner.id)) node.parentIds.push(owner.id);
    if (!owner.childIds.includes(node.id)) owner.childIds.push(node.id);
    node.members.push(member);
    node.uses = [...new Set([...node.uses, ...member.uses])];
    if (member.kind === "tool" && member.read_only === false) node.readOnly = false;
    node.searchText = [node.kind, node.name, node.description, ...node.refs, ...node.uses]
      .join(" ").toLocaleLowerCase();
    edges.push({
      id: `edge:${owner.id}:${node.id}`,
      source: owner.id,
      target: node.id,
      kind: "capability",
    });
    if (member.kind === "skill") skillInstances += 1;
    else toolInstances += 1;
  };

  const addRole = (role: RoleMapRole, parentId: string) => {
    const id = roleId(role.ref);
    const portalRole = portalRoles.get(role.name);
    const node: PanoramaNode = {
      id,
      kind: "role",
      name: role.name,
      description: role.description,
      instructions: role.instructions,
      refs: [role.ref],
      uses: role.uses,
      parentIds: [parentId],
      childIds: [],
      members: [],
      portalRole,
      searchText: [
        "role", role.ref, role.name, role.description, role.instructions,
        portalRole?.division, portalRole?.hand,
      ].filter(Boolean).join(" ").toLocaleLowerCase(),
    };
    byId.set(id, node);
    byId.get(parentId)?.childIds.push(id);
    edges.push({
      id: `edge:${parentId}:${id}`,
      source: parentId,
      target: id,
      kind: "role",
    });
    role.skills.forEach((member) => addMember(member, node));
    role.tools.forEach((member) => addMember(member, node));
    role.roles.forEach((child) => addRole(child, id));
  };

  sourceRoot.roles.forEach((role) => addRole(role, root.id));
  const nodes = [...byId.values()];
  const uniqueSkills = nodes.filter((node) => node.kind === "skill").length;
  const uniqueTools = nodes.filter((node) => node.kind === "tool").length;
  return {
    root,
    nodes,
    edges,
    byId,
    counts: {
      roles: nodes.filter((node) => node.kind === "role").length,
      uniqueSkills,
      uniqueTools,
      skillInstances,
      toolInstances,
      bindings: edges.filter((edge) => edge.kind === "capability").length,
    },
  };
}

function projectGraph(model: PanoramaModel, layer: Layer, query: string, selectedId: string): GraphProjection {
  const normalized = query.trim().toLocaleLowerCase();
  const allowed = new Set(model.nodes
    .filter((node) => node.kind !== "skill" && node.kind !== "tool" || layer === "all" || node.kind === layer)
    .map((node) => node.id));
  let visible = new Set(allowed);

  if (normalized) {
    const hits = model.nodes.filter((node) => allowed.has(node.id) && node.searchText.includes(normalized));
    visible = new Set([model.root.id]);
    const include = (id: string) => {
      if (!allowed.has(id)) return;
      visible.add(id);
      const node = model.byId.get(id);
      node?.parentIds.forEach((parent) => {
        visible.add(parent);
        model.byId.get(parent)?.parentIds.forEach((ancestor) => visible.add(ancestor));
      });
    };
    for (const hit of hits) {
      include(hit.id);
      if (hit.kind === "role") hit.childIds.forEach(include);
      if (hit.kind === "skill" || hit.kind === "tool") hit.parentIds.forEach(include);
      if (hit.kind === "team") allowed.forEach((id) => visible.add(id));
    }
  }

  const visibleEdges = model.edges.filter((edge) => visible.has(edge.source) && visible.has(edge.target));
  const focused = new Set<string>();
  if (visible.has(selectedId) && selectedId !== model.root.id) {
    focused.add(selectedId);
    focused.add(model.root.id);
    for (const edge of visibleEdges) {
      if (edge.source === selectedId || edge.target === selectedId) {
        focused.add(edge.source);
        focused.add(edge.target);
      }
    }
  }

  const visibleNodes = model.nodes.filter((node) => visible.has(node.id));
  return {
    visibleNodes,
    nodes: visibleNodes.map((node) => ({
      data: {
        id: node.id,
        kind: node.kind,
        label: node.kind === "team" ? "TEAM"
          : node.kind === "role" && node.portalRole
            ? `${shortLabel(node.name)}\n${node.portalRole.division}`
            : shortLabel(node.name),
        full: node.name,
        reuse: node.kind === "skill" || node.kind === "tool" ? node.parentIds.length : 1,
        dimmed: focused.size > 0 && !focused.has(node.id) ? 1 : 0,
        focused: focused.has(node.id) ? 1 : 0,
        hit: normalized && node.searchText.includes(normalized) ? 1 : 0,
      },
    })),
    edges: visibleEdges.map((edge) => ({
      data: {
        ...edge,
        dimmed: focused.size > 0 && !(focused.has(edge.source) && focused.has(edge.target)) ? 1 : 0,
        focused: focused.size > 0 && (edge.source === selectedId || edge.target === selectedId) ? 1 : 0,
      },
    })),
  };
}

function shortLabel(value: string): string {
  return value.length > 21 ? `${value.slice(0, 20)}…` : value;
}

function graphStyle() {
  const css = getComputedStyle(document.documentElement);
  const color = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  const ink = color("--ink", "#e6e8ec");
  const muted = color("--muted", "#8d96a5");
  const line = color("--line2", "#3d4654");
  const accent = color("--accent", "#d2a84a");
  const ok = color("--ok", "#46a46b");
  return [
    {
      selector: "node",
      style: {
        label: "data(label)", color: ink, "font-size": "8px", "text-wrap": "wrap",
        "text-max-width": "104px", "text-valign": "center", "text-halign": "center",
        "background-color": muted, "border-width": 1, "border-color": line,
        width: 76, height: 26, shape: "round-rectangle",
      },
    },
    { selector: 'node[kind = "team"]', style: { "background-color": accent, width: 48, height: 48, shape: "diamond", "font-weight": 700 } },
    { selector: 'node[kind = "role"]', style: { "background-color": "#4776b8", width: 94, height: 34, "font-weight": 600 } },
    { selector: 'node[kind = "skill"]', style: { "background-color": ok, width: 76, height: 24 } },
    { selector: 'node[kind = "tool"]', style: { "background-color": "#8067ad", width: 76, height: 24 } },
    { selector: "node[reuse > 1]", style: { "border-width": 3, "border-color": accent } },
    { selector: "node[hit = 1]", style: { "border-width": 4, "border-color": accent } },
    { selector: "node[focused = 1]", style: { "border-width": 4, "border-color": accent, "z-index": 20 } },
    { selector: "node[dimmed = 1]", style: { opacity: 0.14 } },
    {
      selector: "edge",
      style: {
        width: 1, "line-color": line, "target-arrow-color": line,
        "target-arrow-shape": "triangle", "arrow-scale": 0.7,
        "curve-style": "bezier", opacity: 0.55,
      },
    },
    { selector: 'edge[kind = "role"]', style: { width: 1.8, opacity: 0.8 } },
    { selector: "edge[focused = 1]", style: { width: 3, "line-color": accent, "target-arrow-color": accent, opacity: 1, "z-index": 10 } },
    { selector: "edge[dimmed = 1]", style: { opacity: 0.06 } },
  ];
}

export function TeamCapabilityGraph({ value, portal, query, onOpenObject }: {
  value: McpRoleMap;
  portal: TeamPortal;
  query: string;
  onOpenObject: (selection: Selection) => void;
}) {
  const model = useMemo(() => buildModel(value, portal), [value, portal]);
  const [layerRaw, setLayerRaw] = useParam("team_layer", { defaultValue: "all" });
  const layer: Layer = layerRaw === "skill" || layerRaw === "tool" ? layerRaw : "all";
  const [selectedRaw, setSelected] = useParam("team_node", { defaultValue: "team-root", replace: false });
  const selectedId = model?.byId.has(selectedRaw) ? selectedRaw : "team-root";
  const projection = useMemo(
    () => model ? projectGraph(model, layer, query, selectedId) : null,
    [model, layer, query, selectedId],
  );
  const selected = model?.byId.get(selectedId) ?? model?.root;
  const hostRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<CyInstance | null>(null);
  const topologyRef = useRef("");
  const selectRef = useRef(setSelected);
  const [failed, setFailed] = useState(false);
  const [hovered, setHovered] = useState("");
  selectRef.current = setSelected;

  useEffect(() => {
    if (!projection || !hostRef.current) return undefined;
    let disposed = false;
    void (async () => {
      let cytoscape: CytoscapeFactory;
      try {
        cytoscape = await ensureCytoscape();
      } catch {
        if (!disposed) setFailed(true);
        return;
      }
      if (disposed || !hostRef.current) return;
      const topology = `${projection.nodes.map((node) => node.data.id).join("|")}::${projection.edges.map((edge) => edge.data.id).join("|")}`;
      if (cyRef.current && topology === topologyRef.current) {
        cyRef.current.batch(() => {
          for (const element of [...projection.nodes, ...projection.edges]) {
            const hit = cyRef.current?.getElementById(String(element.data.id));
            if (hit?.length) hit.data(element.data);
          }
        });
        return;
      }
      cyRef.current?.destroy();
      const cy = cytoscape({
        container: hostRef.current,
        elements: [...projection.nodes, ...projection.edges],
        style: graphStyle(),
        layout: { name: "dagre", rankDir: "LR", nodeSep: 12, rankSep: 92, edgeSep: 5 },
        minZoom: 0.12,
        maxZoom: 2.8,
      });
      cyRef.current = cy;
      topologyRef.current = topology;
      cy.on("tap", "node", (event) => selectRef.current(event.target.id()));
      cy.on("mouseover", "node", (event) => setHovered(event.target.data("full")));
      cy.on("mouseout", "node", () => setHovered(""));
      // A full fit turns a 95-node graph into confetti. Start at a readable
      // scale on the root and let pan/zoom disclose the rest; search results
      // are small enough to fit as a whole.
      if (query.trim()) cy.fit(undefined, 34);
      else {
        cy.zoom(0.72);
        cy.center(cy.getElementById("team-root"));
      }
    })();
    return () => { disposed = true; };
  }, [projection, query]);

  useEffect(() => () => {
    cyRef.current?.destroy();
    cyRef.current = null;
  }, []);

  if (!model || !projection || !selected) {
    return <div className="oc-surface p-5 text-sm" style={{ color: "var(--muted)" }}>Runtime MCP 图谱中没有 Team 子树。</div>;
  }

  return (
    <div className="grid gap-3.5">
      <header className="oc-team-panorama-head">
        <div>
          <p className="m-0 text-sm font-semibold" style={{ color: "var(--ink)" }}>Team 能力全景</p>
          <p className="m-0 mt-1 max-w-[820px] text-xs leading-5" style={{ color: "var(--muted)" }}>
            这张图以 Contexture 的归属树为骨架，把同名 Skill / Tool 合并成共享节点。连线回答“哪个 Role 持有它”，点击节点查看职责、程序、调用边界和全部真实 ref。
          </p>
        </div>
        <div className="oc-team-panorama-metrics" aria-label="Team 图谱统计">
          <Metric value={model.counts.roles} label="Role" />
          <Metric value={model.counts.uniqueSkills} label={`Skill 类型 · ${model.counts.skillInstances} 实例`} />
          <Metric value={model.counts.uniqueTools} label={`Tool 类型 · ${model.counts.toolInstances} 实例`} />
          <Metric value={model.counts.bindings} label="Role–能力绑定" />
        </div>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="oc-segment" role="tablist" aria-label="能力图显示层">
          <button type="button" role="tab" aria-selected={layer === "all"} onClick={() => setLayerRaw("all")}>Role + Skill + Tool</button>
          <button type="button" role="tab" aria-selected={layer === "skill"} onClick={() => setLayerRaw("skill")}>只看 Skill</button>
          <button type="button" role="tab" aria-selected={layer === "tool"} onClick={() => setLayerRaw("tool")}>只看 Tool</button>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="oc-btn" onClick={() => {
            const cy = cyRef.current;
            if (!cy) return;
            cy.zoom(0.72);
            cy.center(cy.getElementById(selected.id));
          }}>定位当前</button>
          <button type="button" className="oc-btn" onClick={() => cyRef.current?.fit(undefined, 28)}>
            <Maximize2 size={13} aria-hidden />完整全景
          </button>
        </div>
      </div>

      <div className="oc-team-panorama-grid">
        <div className="min-w-0">
          <div className="oc-team-graph-legend" aria-label="图例">
            <Legend kind="team" label="Team 根" />
            <Legend kind="role" label="Role 责任" />
            <Legend kind="skill" label="Skill 方法" />
            <Legend kind="tool" label="Tool 调用" />
            <span>金边 = 被多个 Role 复用</span>
            <span className="ml-auto mono">{hovered || `${projection.visibleNodes.length} nodes`}</span>
          </div>
          {failed ? (
            <div className="oc-surface p-4 text-sm" role="status" style={{ color: "var(--warn)" }}>
              图形库未能载入；下面的节点索引仍可完整浏览。
            </div>
          ) : (
            <div ref={hostRef} className="oc-team-capability-canvas" role="img"
              aria-label={`Team 能力全景：${projection.visibleNodes.length} 个节点、${projection.edges.length} 条关系`} />
          )}
          <NodeIndex nodes={projection.visibleNodes} selectedId={selected.id} onSelect={setSelected} expanded={failed} />
        </div>
        <NodeDetail node={selected} model={model} portal={portal} onSelect={setSelected} onOpenObject={onOpenObject} />
      </div>
    </div>
  );
}

function Metric({ value, label }: { value: number; label: string }) {
  return <div><strong className="mono">{value}</strong><span>{label}</span></div>;
}

function Legend({ kind, label }: { kind: PanoramaKind; label: string }) {
  return <span><i className={`oc-team-legend-dot is-${kind}`} />{label}</span>;
}

function NodeIndex({ nodes, selectedId, onSelect, expanded }: {
  nodes: PanoramaNode[];
  selectedId: string;
  onSelect: (id: string) => void;
  expanded: boolean;
}) {
  const content = <div className="oc-team-node-index-list">
    {nodes.map((node) => <button key={node.id} type="button" aria-pressed={node.id === selectedId}
      onClick={() => onSelect(node.id)}><span className={`is-${node.kind}`}>{node.kind}</span>{node.name}</button>)}
  </div>;
  return expanded ? <div className="mt-2">{content}</div> : (
    <details className="oc-team-node-index mt-2">
      <summary>键盘可用节点索引 · {nodes.length}</summary>
      {content}
    </details>
  );
}

function NodeDetail({ node, model, portal, onSelect, onOpenObject }: {
  node: PanoramaNode;
  model: PanoramaModel;
  portal: TeamPortal;
  onSelect: (id: string) => void;
  onOpenObject: (selection: Selection) => void;
}) {
  const children = node.childIds.map((id) => model.byId.get(id)).filter((item): item is PanoramaNode => Boolean(item));
  const parents = node.parentIds.map((id) => model.byId.get(id)).filter((item): item is PanoramaNode => Boolean(item));
  const canOpen = node.kind === "role" ? Boolean(node.portalRole)
    : node.kind === "skill" || node.kind === "tool" ? portal.resources.some((resource) => resource.name === node.name)
      : false;
  return (
    <aside className="oc-team-node-detail" aria-label={`${node.name} 节点详情`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <span className={`oc-team-kind is-${node.kind}`}>{node.kind}</span>
          <h2 className="m-0 mt-2 break-words text-lg font-semibold" style={{ color: "var(--ink)" }}>{node.name}</h2>
        </div>
        {(node.kind === "skill" || node.kind === "tool") && <span className="oc-tag mono">{node.parentIds.length} Roles</span>}
      </div>
      <p className="m-0 mt-3 text-sm leading-6" style={{ color: "var(--ink-dim)" }}>{node.description || "未声明路由描述。"}</p>

      {node.portalRole && <DetailSection title="运行身份">
        <div className="flex flex-wrap gap-1.5">
          <span className="oc-tag">{node.portalRole.division}</span>
          <span className="oc-tag">Hand · {node.portalRole.hand}</span>
          {node.portalRole.is_orchestrator && <span className="oc-tag" style={{ color: "var(--accent)" }}>编排器</span>}
        </div>
      </DetailSection>}

      {children.length > 0 && <DetailSection title={node.kind === "team" ? "Role 子树" : "组成能力"}>
        <NodeButtons nodes={children} onSelect={onSelect} />
      </DetailSection>}

      {(node.kind === "skill" || node.kind === "tool") && <DetailSection title="被哪些 Role 持有">
        <NodeButtons nodes={parents} onSelect={onSelect} />
        <p className="m-0 mt-2 text-[11px] leading-4" style={{ color: "var(--muted)" }}>
          图中按 kind + name 合并展示；下面的 ref 仍是 Contexture 编译出的独立实例。
        </p>
      </DetailSection>}

      {node.kind === "tool" && <DetailSection title="执行边界">
        <span className="oc-tag" style={{ color: node.readOnly ? "var(--ok)" : "var(--warn)" }}>
          {node.readOnly ? "只读 Tool" : "可能写入"}
        </span>
        <p className="m-0 mt-2 text-[11px] leading-4" style={{ color: "var(--muted)" }}>Tool 是框架可确定性调用的节点；模型判断型程序属于 Skill。</p>
      </DetailSection>}

      {node.uses.length > 0 && <DetailSection title="Uses 依赖边">
        <div className="flex flex-wrap gap-1.5">{node.uses.map((ref) => <span key={ref} className="oc-tag mono">{ref}</span>)}</div>
      </DetailSection>}

      {node.instructions && <details className="oc-team-node-instructions">
        <summary>边界与完整说明</summary>
        <p>{node.instructions}</p>
      </details>}

      <DetailSection title="Contexture 地址">
        <div className="grid gap-1.5">{node.refs.map((ref) => <code key={ref} className="oc-team-ref">{ref}</code>)}</div>
      </DetailSection>

      {canOpen && <button type="button" className="oc-btn mt-4" onClick={() => onOpenObject({
        kind: node.kind === "role" ? "role" : "resource", name: node.name,
      })}>打开业务对象详情 →</button>}
    </aside>
  );
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="mt-5"><h3 className="m-0 mb-2 text-[11px] font-semibold uppercase tracking-[0.08em]" style={{ color: "var(--muted)" }}>{title}</h3>{children}</section>;
}

function NodeButtons({ nodes, onSelect }: { nodes: PanoramaNode[]; onSelect: (id: string) => void }) {
  return <div className="flex flex-wrap gap-1.5">{nodes.map((item) => <button key={item.id} type="button"
    className="oc-chip" onClick={() => onSelect(item.id)}><span className={`oc-team-mini-dot is-${item.kind}`} />{item.name}</button>)}</div>;
}
