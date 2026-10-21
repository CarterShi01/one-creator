import { useEffect, useMemo, type CSSProperties, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { F4HierarchyBrowser } from "@/floorplans";
import { operationsQueries } from "@/query";
import { useWorkspaceUi } from "@/state";
import { EvidenceFooter } from "@/ui";
import { buildTeamGraph, projectTeamGraph, type TeamGraphMember, type TeamGraphModel, type TeamGraphNode } from "./team-graph";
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

function pathTo(model: TeamGraphModel, id: string): TeamGraphNode[] {
  const result: TeamGraphNode[] = [];
  const seen = new Set<string>();
  let node = model.byId.get(id);
  while (node && !seen.has(node.id)) {
    result.unshift(node); seen.add(node.id);
    node = node.parentIds[0] ? model.byId.get(node.parentIds[0]) : undefined;
  }
  return result;
}

function NodeDetail({ model, selected, onSelect, onOpen }: { readonly model: TeamGraphModel; readonly selected: TeamGraphNode; readonly onSelect: (id: string) => void; readonly onOpen: (ref: string) => void }) {
  const children = selected.childIds.map((id) => model.byId.get(id)).filter((node): node is TeamGraphNode => Boolean(node));
  const skills = selected.members.filter((member) => member.kind === "skill");
  const tools = selected.members.filter((member) => member.kind === "tool");
  const path = pathTo(model, selected.id);
  const assignable = selected.portalRole && "assignable" in selected.portalRole
    ? selected.portalRole.assignable : selected.kind === "role" && Boolean(selected.portalRole);
  return <article id="team-node-detail" className="oc-m8-node-detail" aria-label={`${selected.label} Role 详情`}><nav className="oc-m8-role-breadcrumb" aria-label="Role 路径">{path.map((node, index) => <button type="button" key={node.id} aria-current={node.id === selected.id || undefined} onClick={() => onSelect(node.id)}>{index ? "/ " : ""}{node.label}</button>)}</nav><header><span>{selected.kind}</span><h2>{selected.label}</h2>{selected.kind === "role" ? <strong>{selected.members.length} members</strong> : null}</header><p>{selected.description || "未声明路由描述。"}</p>
    {selected.kind === "role" ? <section><h3>运行身份</h3><div className="oc-m8-detail-tags">{selected.portalRole ? <><small>{selected.portalRole.division}</small><small>Hand · {selected.portalRole.hand}</small>{selected.portalRole.is_orchestrator ? <small>编排器</small> : null}</> : null}<small>{assignable ? "可分配工作" : "结构 Role"}</small></div></section> : null}
    {children.length ? <section><h3>子 Role</h3><NodeButtons nodes={children} onSelect={onSelect} /></section> : null}
    {selected.kind === "role" ? <><CapabilityMembers kind="skill" members={skills} onOpen={onOpen} /><CapabilityMembers kind="tool" members={tools} onOpen={onOpen} /></> : null}
    {selected.uses.length ? <section><h3>Uses 依赖</h3><div className="oc-m8-detail-tags">{selected.uses.map((ref) => <small key={ref}>{ref}</small>)}</div></section> : null}
    {selected.instructions ? <details className="oc-m8-node-instructions"><summary>边界与完整说明</summary><p>{selected.instructions}</p></details> : null}
    <section><h3>Contexture 地址</h3><div className="oc-m8-node-refs">{selected.refs.map((ref) => <code key={ref}>{ref}</code>)}</div></section>
    {selected.sources.length ? <details><summary>声明来源 · {selected.sources.length}</summary>{selected.sources.map((source) => <code key={source}>{source}</code>)}</details> : null}
    {selected.objectRef ? <button type="button" data-restoration-key={`team-object:${selected.objectRef}`} onClick={() => onOpen(selected.objectRef!)}>打开 Role 对象与治理详情 →</button> : selected.kind !== "team" ? <p className="oc-m8-object-gap">该 Role 存在于编译 Role Map，但没有对应的 Team 门户对象。</p> : null}
  </article>;
}

function TeamRoleDirectory({ model, visibleIds, selectedId, query, onSelect }: { readonly model: TeamGraphModel; readonly visibleIds: ReadonlySet<string>; readonly selectedId: string; readonly query: string; readonly onSelect: (id: string) => void }) {
  const expandedIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const selectedPath = useMemo(() => pathTo(model, selectedId), [model, selectedId]);
  useEffect(() => {
    setExpanded(`team-role:${model.rootId}`, true);
    for (const node of selectedPath.slice(0, -1)) setExpanded(`team-role:${node.id}`, true);
  }, [model.rootId, selectedPath, setExpanded]);
  const rows: Array<{ node: TeamGraphNode; depth: number; expanded: boolean }> = [];
  const append = (id: string, depth: number) => {
    const node = model.byId.get(id);
    if (!node || !visibleIds.has(id)) return;
    const expanded = Boolean(query.trim()) || expandedIds.has(`team-role:${id}`) || selectedPath.some((item) => item.id === id && id !== selectedId);
    rows.push({ node, depth, expanded });
    if (expanded) for (const child of node.childIds) append(child, depth + 1);
  };
  append(model.rootId, 0);
  const keyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>("button[data-role-row]");
    if (!button) return;
    const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("button[data-role-row]")];
    const index = buttons.indexOf(button);
    if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      const target = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 : Math.max(0, Math.min(buttons.length - 1, index + (event.key === "ArrowDown" ? 1 : -1)));
      buttons[target]?.focus();
      return;
    }
    const node = model.byId.get(button.dataset.roleRow ?? "");
    if (!node) return;
    const expanded = expandedIds.has(`team-role:${node.id}`) || selectedPath.some((item) => item.id === node.id && node.id !== selectedId);
    if (event.key === "ArrowRight" && node.childIds.length) {
      event.preventDefault();
      if (!expanded) setExpanded(`team-role:${node.id}`, true);
      else buttons[index + 1]?.focus();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (expanded && node.childIds.length) setExpanded(`team-role:${node.id}`, false);
      else if (node.parentIds[0]) event.currentTarget.querySelector<HTMLButtonElement>(`button[data-role-row="${CSS.escape(node.parentIds[0])}"]`)?.focus();
    }
  };
  return <section className="oc-m8-team-directory"><header><span>TEAM / ROLE</span><strong>{model.counts.roles} Roles</strong></header><nav aria-label="Role 路径">{selectedPath.map((node, index) => <button type="button" key={node.id} aria-current={node.id === selectedId || undefined} onClick={() => onSelect(node.id)}>{index ? "/ " : ""}{node.label}</button>)}</nav><div role="tree" aria-label="Team Role 目录" onKeyDown={keyDown}>{rows.map(({ node, depth, expanded }) => <button type="button" role="treeitem" data-role-row={node.id} key={node.id} style={{ "--role-indent": `${depth * 18}px` } as CSSProperties} aria-level={depth + 1} aria-expanded={node.childIds.length ? expanded : undefined} aria-current={node.id === selectedId || undefined} onClick={() => { if (node.childIds.length) setExpanded(`team-role:${node.id}`, node.id === selectedId ? !expanded : true); onSelect(node.id); }}><span aria-hidden>{node.kind === "team" ? "◇" : node.childIds.length ? expanded ? "⌄" : "›" : "□"}</span><strong>{node.label}</strong><small>{node.ref}</small><em>{node.kind === "role" ? `${node.members.length} 成员` : `${node.childIds.length} Role`}</em></button>)}</div></section>;
}

export function TeamPanorama({ page, route, onNavigate }: { readonly page: SpacePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const roleMap = useQuery(operationsQueries.teamTree());
  const model = useMemo(() => roleMap.data ? buildTeamGraph(roleMap.data) : null, [roleMap.data]);
  const query = route.params.q ?? "";
  const selectedId = model?.byId.has(route.params.team_node ?? "") ? route.params.team_node! : model?.rootId ?? "";
  const selected = model?.byId.get(selectedId);
  const projection = useMemo(() => model ? projectTeamGraph(model, query, selectedId) : null, [model, query, selectedId]);
  const select = (id: string) => onNavigate(currentPatch({ team_node: id === model?.rootId ? null : id }));

  if (roleMap.isPending) return <section className="oc-m8-state" aria-busy="true"><span>TEAM DIRECTORY</span><h1>正在读取 Team Role 目录</h1></section>;
  if (roleMap.isError) return <section className="oc-m8-state" role="alert"><span>ROLE MAP</span><h1>Team Role 目录不可达</h1><p>{errorText(roleMap.error)}</p><button type="button" onClick={() => void roleMap.refetch()}>重试</button></section>;
  if (!model || !projection || !selected) return <section className="oc-m8-state" role="alert"><span>TEAM ROOT</span><h1>Runtime Role Map 中没有 Team 子树</h1><p>不会用其他运行根伪造成团队关系。</p></section>;

  return <F4HierarchyBrowser label="Team Role 目录" state={sourceState(page)} route={{ canonicalHref: "/?v=map&kind=team", secondarySelectionActive: Boolean(route.params.team_node), restorationKey: "team-directory-title" }} onNavigate={onNavigate}
    identity={<TeamIdentity page={page} lens="directory" />}
    tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m8-graph-tools"><label>搜索 Role 或成员能力<input type="search" value={query} onChange={(event) => replacePatch({ q: event.target.value || null })} placeholder="Role、Skill、Tool…" /></label><span>{projection.nodes.filter((node) => node.kind === "role").length} / {model.counts.roles} Roles</span></div>}
    secondary={<TeamRoleDirectory model={model} visibleIds={projection.visibleIds} selectedId={selectedId} query={query} onSelect={select} />}
    primary={<div className="oc-m8-directory-primary" id="team-directory-title" tabIndex={-1}><TeamStatsStrip page={page} model={model} /><div className="oc-m8-panorama-intro"><div><span>CONTEXTURE RUNTIME</span><h2>Team 是 Role 的目录</h2><p>树只表达 Team 与 Role 的职责层级。Skill、Tool、MCP 和连接都留在 Role 页面内，不再伪装成组织节点。</p></div></div><NodeDetail model={model} selected={selected} onSelect={select} onOpen={(ref) => onNavigate(currentPatch({ obj: ref }))} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations + compiled Role Map" }, { label: "Digest", value: roleMap.data!.content_digest }, { label: "Capability members", value: String(model.counts.bindings) }]} />} />;
}
