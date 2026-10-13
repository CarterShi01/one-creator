import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter } from "@/ui";
import { operationsQueries } from "@/query";
import { buildTeamGraph, projectTeamGraph, TeamGraphCanvas, type TeamGraphMember, type TeamGraphModel, type TeamGraphNode } from "./team-graph";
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

function CapabilityMembers({ kind, members, onOpen }: { readonly kind: "skill" | "tool"; readonly members: readonly TeamGraphMember[]; readonly onOpen: (ref: string) => void }) {
  return <section><h3>{kind === "skill" ? "Skills · 方法能力" : "Tools · 调用边界"} · {members.length}</h3><div className="oc-m8-capability-members">{members.length ? members.map((member) => <button key={member.id} type="button" onClick={() => onOpen(member.objectRef!)} title={`打开 ${member.name} ${member.kind} 详情`}>
    <span data-kind={member.kind}>{member.kind}</span><strong>{member.name}</strong><small>{member.description || "未声明能力说明"}</small><code>{member.refs[0]}</code><em>{member.kind === "tool" ? member.readOnly ? "只读" : "可能写入" : "查看完整流程"} · 打开详情 →</em>
  </button>) : <p>这个 Role 没有声明 {kind === "skill" ? "Skill" : "Tool"} 成员。</p>}</div></section>;
}

function NodeDetail({ model, selected, onSelect, onOpen }: { readonly model: TeamGraphModel; readonly selected: TeamGraphNode; readonly onSelect: (id: string) => void; readonly onOpen: (ref: string) => void }) {
  const children = selected.childIds.map((id) => model.byId.get(id)).filter((node): node is TeamGraphNode => Boolean(node));
  const skills = selected.members.filter((member) => member.kind === "skill");
  const tools = selected.members.filter((member) => member.kind === "tool");
  return <aside id="team-node-detail" className="oc-m8-node-detail" aria-label={`${selected.label} 节点详情`}><header><span>{selected.kind}</span><h2>{selected.label}</h2>{selected.kind === "role" ? <strong>{selected.members.length} members</strong> : null}</header><p>{selected.description || "未声明路由描述。"}</p>
    {selected.portalRole ? <section><h3>运行身份</h3><div className="oc-m8-detail-tags"><small>{selected.portalRole.division}</small><small>Hand · {selected.portalRole.hand}</small>{selected.portalRole.is_orchestrator ? <small>编排器</small> : null}</div></section> : null}
    {children.length ? <section><h3>Role 子树</h3><NodeButtons nodes={children} onSelect={onSelect} /></section> : null}
    {selected.kind === "role" ? <><CapabilityMembers kind="skill" members={skills} onOpen={onOpen} /><CapabilityMembers kind="tool" members={tools} onOpen={onOpen} /></> : null}
    {selected.uses.length ? <section><h3>Uses 依赖边</h3><div className="oc-m8-detail-tags">{selected.uses.map((ref) => <small key={ref}>{ref}</small>)}</div></section> : null}
    {selected.instructions ? <details className="oc-m8-node-instructions"><summary>边界与完整说明</summary><p>{selected.instructions}</p></details> : null}
    <section><h3>Contexture 地址</h3><div className="oc-m8-node-refs">{selected.refs.map((ref) => <code key={ref}>{ref}</code>)}</div></section>
    {selected.sources.length ? <details><summary>声明来源 · {selected.sources.length}</summary>{selected.sources.map((source) => <code key={source}>{source}</code>)}</details> : null}
    {selected.objectRef ? <button type="button" data-restoration-key={`team-object:${selected.objectRef}`} onClick={() => onOpen(selected.objectRef!)}>打开 Role 对象详情 →</button> : selected.kind !== "team" ? <p className="oc-m8-object-gap">该 Role 存在于编译 Role Map，但没有对应的 Team 门户对象。</p> : null}
  </aside>;
}

export function TeamPanorama({ page, route, onNavigate }: { readonly page: SpacePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const portal = page.team.portal!;
  const roleMap = useQuery(operationsQueries.roleMap());
  const model = useMemo(() => roleMap.data ? buildTeamGraph(roleMap.data, portal) : null, [portal, roleMap.data]);
  const query = route.params.q ?? "";
  const selectedId = model?.byId.has(route.params.team_node ?? "") ? route.params.team_node! : model?.rootId ?? "";
  const selected = model?.byId.get(selectedId);
  const projection = useMemo(() => model ? projectTeamGraph(model, query, selectedId) : null, [model, query, selectedId]);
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
  const select = (id: string) => {
    onNavigate(currentPatch({ team_node: id }));
    window.requestAnimationFrame(() => document.getElementById("team-node-detail")?.scrollIntoView({ block: "start" }));
  };
  const visibleRoleCount = projection?.nodes.filter((node) => node.kind === "role").length ?? 0;

  if (roleMap.isPending) return <F7GraphObjectDetail label="团队能力全景" state={sourceState(page)} route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} primary={<section className="oc-m8-state" aria-busy="true"><span>GRAPH ENGINE</span><h1>正在读取 Team 能力全景</h1></section>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "compiled Role Map" }]} />} />;
  if (roleMap.isError) return <F7GraphObjectDetail label="团队能力全景" state="partial" route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} primary={<section className="oc-m8-state" role="alert"><span>ROLE MAP</span><h1>能力图不可达</h1><p>{errorText(roleMap.error)}</p><button type="button" onClick={() => void roleMap.refetch()}>重试</button></section>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "role-map unavailable" }]} />} />;
  if (!model || !projection || !canvasProjection || !selected) return <F7GraphObjectDetail label="团队能力全景" state="partial" route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} primary={<section className="oc-m8-state" role="alert"><span>TEAM ROOT</span><h1>Runtime Role Map 中没有 Team 子树</h1><p>不会用其他运行根伪造成团队关系。</p></section>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team root missing" }]} />} />;

  return <F7GraphObjectDetail label="团队能力全景" state={sourceState(page)} route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", detailPresentation: "split", detailPersistent: true, selectionActive: Boolean(route.params.team_node), restorationKey: "team-panorama-title" }} identity={<TeamIdentity page={page} lens="panorama" />} tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />} toolbar={<div className="oc-m8-graph-tools"><label>搜索 Role 或成员能力<input type="search" value={query} onChange={(event) => replacePatch({ q: event.target.value || null })} placeholder="Role、Skill、Tool…" /></label><span>{visibleRoleCount} Roles · {projection.edges.length} reporting lines</span></div>} primary={<div id="team-panorama-title" tabIndex={-1}><TeamStatsStrip page={page} model={model} /><div className="oc-m8-panorama-intro"><div><span>CONTEXTURE RUNTIME</span><h2>Team Role 全景</h2><p>图只表达 Team 与 Role 的职责层级。Skill 和 Tool 是 Role 的成员，不再伪装成组织叶子；选择 Role 后在右侧查看并进入具体能力对象。</p></div></div><div className="oc-m8-graph-legend" aria-label="图例"><span data-kind="team">Team 根</span><span data-kind="role">Role 职责</span><small>Skill / Tool 在所选 Role 的右侧详情中</small></div>{canvasProjection.nodes.length < projection.nodes.length ? <p className="oc-m8-graph-boundary" role="status">当前 Role 过多，画布先呈现 {canvasProjection.nodes.length} 个 Team / Role 节点；搜索或键盘索引仍覆盖全部 {visibleRoleCount} 个 Role。</p> : null}<TeamGraphCanvas model={model} projection={canvasProjection} selectedId={selectedId} onSelect={select} /><details className="oc-m8-access-index"><summary>键盘可用 Team / Role 索引 · {projection.nodes.length}</summary><div>{projection.nodes.slice(0, limit).map((node) => <button type="button" key={node.id} aria-current={node.id === selectedId || undefined} onClick={() => select(node.id)}><span>{node.label}</span><small>{node.kind} · {node.refs.length} ref{node.kind === "role" ? ` · ${node.members.length} members` : ""}</small></button>)}{limit < projection.nodes.length ? <button type="button" onClick={() => setLimit((value) => value + 180)}>继续载入 180 个</button> : null}</div></details></div>} detail={<NodeDetail model={model} selected={selected} onSelect={select} onOpen={(ref) => onNavigate(currentPatch({ obj: ref }))} />} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations + compiled Role Map" }, { label: "Role nodes", value: `${visibleRoleCount} / ${model.counts.roles}` }, { label: "Capability members", value: String(model.counts.bindings) }]} />} />;
}
