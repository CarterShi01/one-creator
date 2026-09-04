import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter } from "@/ui";
import { operationsQueries } from "@/query";
import { buildTeamGraph, projectTeamGraph, TeamGraphCanvas, type TeamGraphLayer, type TeamGraphModel, type TeamGraphNode } from "./team-graph";
import { currentPatch, errorText, replacePatch, sourceState, TeamIdentity, TeamTabs } from "./team-shared";

function TeamStatsStrip({ page, model }: { readonly page: SpacePage; readonly model: TeamGraphModel }) {
  const portal = page.team.portal!;
  const items = [
    ["ROLES", model.counts.roles, `${page.team.divisions.length} divisions`],
    ["SKILLS", model.counts.uniqueSkills, `${model.counts.skillInstances} instances`],
    ["TOOLS", model.counts.uniqueTools, `${model.counts.toolInstances} instances`],
    ["BINDINGS", model.counts.bindings, "role → capability"],
    ["SOURCES", portal.stats.marketplaces, portal.stats.by_kind.map((item) => `${item.kind} ${item.count}`).join(" · ")],
    ["ATTENTION", (portal.stats.pending_drafts ?? portal.drafts?.length ?? 0) + portal.health.length, `${portal.stats.pending_drafts ?? portal.drafts?.length ?? 0} drafts · ${portal.health.length} health`],
  ] as const;
  return <section className="oc-m8-team-stats" aria-label="团队能力读数">{items.map(([label, value, note]) => <div key={label} data-tone={label === "ATTENTION" && value > 0 ? "attention" : undefined}><span>{label}</span><strong>{value}</strong><small title={note}>{note}</small></div>)}</section>;
}

function NodeButtons({ nodes, onSelect }: { readonly nodes: readonly TeamGraphNode[]; readonly onSelect: (id: string) => void }) {
  return <div className="oc-m8-node-buttons">{nodes.map((node) => <button key={node.id} type="button" data-kind={node.kind} onClick={() => onSelect(node.id)}>{node.label}</button>)}</div>;
}

function NodeDetail({ model, selected, onSelect, onOpen }: { readonly model: TeamGraphModel; readonly selected: TeamGraphNode; readonly onSelect: (id: string) => void; readonly onOpen: (ref: string) => void }) {
  const parents = selected.parentIds.map((id) => model.byId.get(id)).filter((node): node is TeamGraphNode => Boolean(node));
  const children = selected.childIds.map((id) => model.byId.get(id)).filter((node): node is TeamGraphNode => Boolean(node));
  return <aside className="oc-m8-node-detail" aria-label={`${selected.label} 节点详情`}><header><span>{selected.kind}</span><h2>{selected.label}</h2>{selected.kind === "skill" || selected.kind === "tool" ? <strong>{selected.parentIds.length} Roles</strong> : null}</header><p>{selected.description || "未声明路由描述。"}</p>
    {selected.portalRole ? <section><h3>运行身份</h3><div className="oc-m8-detail-tags"><small>{selected.portalRole.division}</small><small>Hand · {selected.portalRole.hand}</small>{selected.portalRole.is_orchestrator ? <small>编排器</small> : null}</div></section> : null}
    {children.length ? <section><h3>{selected.kind === "team" ? "Role 子树" : "组成能力"}</h3><NodeButtons nodes={children} onSelect={onSelect} /></section> : null}
    {(selected.kind === "skill" || selected.kind === "tool") && parents.length ? <section><h3>被哪些 Role 持有</h3><NodeButtons nodes={parents} onSelect={onSelect} /><p>图中按 kind + name 合并；下方 ref 仍是 Contexture 编译出的独立实例。</p></section> : null}
    {selected.kind === "tool" ? <section><h3>执行边界</h3><div className="oc-m8-detail-tags"><small>{selected.readOnly ? "只读 Tool" : "可能写入"}</small></div><p>Tool 是框架可确定性调用的节点；模型判断型程序属于 Skill。</p></section> : null}
    {selected.uses.length ? <section><h3>Uses 依赖边</h3><div className="oc-m8-detail-tags">{selected.uses.map((ref) => <small key={ref}>{ref}</small>)}</div></section> : null}
    {selected.instructions ? <details className="oc-m8-node-instructions"><summary>边界与完整说明</summary><p>{selected.instructions}</p></details> : null}
    <section><h3>Contexture 地址</h3><div className="oc-m8-node-refs">{selected.refs.map((ref) => <code key={ref}>{ref}</code>)}</div></section>
    {selected.sources.length ? <details><summary>声明来源 · {selected.sources.length}</summary>{selected.sources.map((source) => <code key={source}>{source}</code>)}</details> : null}
    {selected.objectRef ? <button type="button" data-restoration-key={`team-object:${selected.objectRef}`} onClick={() => onOpen(selected.objectRef!)}>打开业务对象详情 →</button> : selected.kind !== "team" ? <p className="oc-m8-object-gap">该节点存在于编译 Role Map，但没有对应的 Team 门户对象。</p> : null}
  </aside>;
}

export function TeamPanorama({ page, route, onNavigate }: { readonly page: SpacePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const portal = page.team.portal!;
  const roleMap = useQuery(operationsQueries.roleMap());
  const model = useMemo(() => roleMap.data ? buildTeamGraph(roleMap.data, portal) : null, [portal, roleMap.data]);
  const layer = (["skill", "tool"].includes(route.params.team_layer ?? "") ? route.params.team_layer : "all") as TeamGraphLayer;
  const query = route.params.q ?? "";
  const selectedId = model?.byId.has(route.params.team_node ?? "") ? route.params.team_node! : model?.rootId ?? "";
  const selected = model?.byId.get(selectedId);
  const projection = useMemo(() => model ? projectTeamGraph(model, layer, query, selectedId) : null, [layer, model, query, selectedId]);
  const canvasProjection = useMemo(() => {
    if (!projection || !model || projection.nodes.length <= 600) return projection;
    const visibleIds = new Set(projection.nodes.slice(0, 360).map((node) => node.id));
    visibleIds.add(model.rootId);
    visibleIds.add(selectedId);
    for (const id of projection.focusedIds) visibleIds.add(id);
    return {
      ...projection,
      nodes: projection.nodes.filter((node) => visibleIds.has(node.id)),
      edges: projection.edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target)),
      visibleIds,
    };
  }, [model, projection, selectedId]);
  const [limit, setLimit] = useState(180);
  const select = (id: string) => onNavigate(currentPatch({ team_node: id }));

  if (roleMap.isPending) return <F7GraphObjectDetail label="团队能力全景" state={sourceState(page)} route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} primary={<section className="oc-m8-state" aria-busy="true"><span>GRAPH ENGINE</span><h1>正在读取 Team 能力全景</h1></section>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "compiled Role Map" }]} />} />;
  if (roleMap.isError) return <F7GraphObjectDetail label="团队能力全景" state="partial" route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} primary={<section className="oc-m8-state" role="alert"><span>ROLE MAP</span><h1>能力图不可达</h1><p>{errorText(roleMap.error)}</p><button type="button" onClick={() => void roleMap.refetch()}>重试</button></section>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "role-map unavailable" }]} />} />;
  if (!model || !projection || !canvasProjection || !selected) return <F7GraphObjectDetail label="团队能力全景" state="partial" route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} primary={<section className="oc-m8-state" role="alert"><span>TEAM ROOT</span><h1>Runtime Role Map 中没有 Team 子树</h1><p>不会用其他运行根伪造成团队关系。</p></section>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team root missing" }]} />} />;

  return <F7GraphObjectDetail label="团队能力全景" state={sourceState(page)} route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} toolbar={<div className="oc-m8-graph-tools"><label>搜索能力<input type="search" value={query} onChange={(event) => replacePatch({ q: event.target.value || null })} placeholder="Role、Skill、Tool…" /></label><label>显示层<select value={layer} onChange={(event) => replacePatch({ team_layer: event.target.value === "all" ? null : event.target.value, team_node: null })}><option value="all">Role + Skill + Tool</option><option value="skill">只看 Skill</option><option value="tool">只看 Tool</option></select></label><span>{projection.nodes.length} nodes · {projection.edges.length} relations</span></div>} primary={<div id="team-panorama-title" tabIndex={-1}><TeamStatsStrip page={page} model={model} /><div className="oc-m8-panorama-intro"><div><span>CONTEXTURE RUNTIME</span><h2>Team 能力全景</h2><p>以 Contexture 归属树为骨架，把同名 Skill / Tool 合并成共享节点；连线回答哪个 Role 持有它，详情保留全部真实 ref。</p></div></div><div className="oc-m8-graph-legend" aria-label="图例"><span data-kind="team">Team 根</span><span data-kind="role">Role 责任</span><span data-kind="skill">Skill 方法</span><span data-kind="tool">Tool 调用</span><small>橙色描边表示被多个 Role 复用</small></div>{canvasProjection.nodes.length < projection.nodes.length ? <p className="oc-m8-graph-boundary" role="status">当前关系过密，画布先呈现 {canvasProjection.nodes.length} 个节点；搜索或键盘索引仍覆盖全部 {projection.nodes.length} 个节点。</p> : null}<TeamGraphCanvas model={model} projection={canvasProjection} selectedId={selectedId} onSelect={select} /><details className="oc-m8-access-index"><summary>键盘可用节点索引 · {projection.nodes.length}</summary><div>{projection.nodes.slice(0, limit).map((node) => <button type="button" key={node.id} aria-current={node.id === selectedId || undefined} onClick={() => select(node.id)}><span>{node.label}</span><small>{node.kind} · {node.refs.length} ref · {node.instances} instance</small></button>)}{limit < projection.nodes.length ? <button type="button" onClick={() => setLimit((value) => value + 180)}>继续载入 180 个</button> : null}</div></details></div>} detail={<NodeDetail model={model} selected={selected} onSelect={select} onOpen={(ref) => onNavigate(currentPatch({ obj: ref }))} />} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations + compiled Role Map" }, { label: "Nodes", value: `${projection.nodes.length} / ${model.nodes.length}` }, { label: "Bindings", value: String(model.counts.bindings) }]} />} />;
}
