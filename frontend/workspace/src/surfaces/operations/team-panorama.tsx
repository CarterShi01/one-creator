import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { F4HierarchyBrowser } from "@/floorplans";
import { operationsQueries } from "@/query";
import { useWorkspaceUi } from "@/state";
import { AccessibleTree, EvidenceFooter, SectionNavigation, type AccessibleTreeRow } from "@/ui";
import { DisclosurePath, ProcedureDocument, ToolInputContract } from "./capability-detail";
import { buildTeamGraph, projectTeamGraph, type TeamGraphMember, type TeamGraphModel, type TeamGraphNode } from "./team-graph";
import { currentPatch, errorText, replacePatch, sourceState, TeamIdentity } from "./team-shared";

type TeamView = "overview" | "skills" | "mcp" | "tools";

function TeamStatsStrip({ page, model, managed }: { readonly page: SpacePage; readonly model: TeamGraphModel; readonly managed: boolean }) {
  const portal = page.team.portal!;
  const divisions = managed ? new Set(model.nodes.flatMap((node) => node.portalRole?.division ? [node.portalRole.division] : [])).size : page.team.divisions.length;
  const items = [
    ["ROLES", model.counts.roles, `${divisions} divisions`],
    ["SKILLS", model.counts.uniqueSkills, `${model.counts.skillInstances} bindings`],
    ["MCP", model.counts.uniqueMcp, `${model.counts.mcpInstances} bindings`],
    ["TOOLS", model.counts.uniqueTools, `${model.counts.toolInstances} bindings`],
    ["ATTENTION", (portal.stats.pending_drafts ?? portal.drafts?.length ?? 0) + portal.health.length, `${portal.stats.pending_drafts ?? portal.drafts?.length ?? 0} drafts · ${portal.health.length} health${managed ? " · 独立治理读取" : ""}`],
  ] as const;
  return <section className="oc-m8-team-stats" aria-label="团队能力读数">{items.map(([label, value, note]) => <div key={label} data-tone={label === "ATTENTION" && value > 0 ? "attention" : undefined}><span>{label}</span><strong>{value}</strong><small title={note}>{note}</small></div>)}</section>;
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

function counts(node: TeamGraphNode): { skills: number; mcp: number; tools: number } {
  return {
    skills: node.members.filter((member) => member.kind === "skill").length,
    mcp: node.members.filter((member) => member.kind === "mcp").length,
    tools: node.members.filter((member) => member.kind === "tool").length,
  };
}

function TeamRoleDirectory({ model, visibleIds, selectedId, query, onSelect }: {
  readonly model: TeamGraphModel;
  readonly visibleIds: ReadonlySet<string>;
  readonly selectedId: string;
  readonly query: string;
  readonly onSelect: (id: string) => void;
}) {
  const expandedIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const selectedPath = useMemo(() => pathTo(model, selectedId), [model, selectedId]);
  useEffect(() => {
    setExpanded(`team-role:${model.rootId}`, true);
    for (const node of selectedPath.slice(0, -1)) setExpanded(`team-role:${node.id}`, true);
  }, [model.rootId, selectedPath, setExpanded]);
  const rows: AccessibleTreeRow[] = [];
  const append = (id: string, depth: number) => {
    const node = model.byId.get(id);
    if (!node || !visibleIds.has(id)) return;
    const expanded = Boolean(query.trim()) || expandedIds.has(`team-role:${id}`) || selectedPath.some((item) => item.id === id && id !== selectedId);
    const value = counts(node);
    rows.push({
      id: node.id,
      depth,
      label: node.label,
      secondary: node.ref,
      expandable: node.childIds.length > 0,
      expanded,
      selected: node.id === selectedId,
      icon: node.kind === "team" ? "◇" : "□",
      metadata: node.kind === "team"
        ? `${node.childIds.length} Role · ${value.skills}S · ${value.mcp}M · ${value.tools}T`
        : `${node.childIds.length ? `${node.childIds.length} Role · ` : ""}${value.skills}S · ${value.mcp}M · ${value.tools}T`,
    });
    if (expanded) for (const child of node.childIds) append(child, depth + 1);
  };
  append(model.rootId, 0);
  return <section className="oc-m8-team-directory">
    <header><span>TEAM / ROLE</span><strong>{model.counts.roles} Roles</strong></header>
    <nav aria-label="Role 路径">{selectedPath.map((node, index) => <button type="button" key={node.id} aria-current={node.id === selectedId || undefined} onClick={() => onSelect(node.id)}>{index ? "/ " : ""}{node.label}</button>)}</nav>
    <AccessibleTree rows={rows} label="Team Role 目录" onSelect={onSelect} onToggle={(id, expanded) => setExpanded(`team-role:${id}`, expanded)} />
  </section>;
}

function MemberDetail({ member }: { readonly member: TeamGraphMember }) {
  return <article className="oc-m8-capability-detail">
    <header><span>{member.kind.toUpperCase()}</span><h3>{member.name}</h3><small>{member.instances > 1 ? `${member.instances} 个 Role 绑定` : "当前 Role 绑定"}</small></header>
    <p>{member.description || "未声明能力说明。"}</p>
    {member.kind === "skill" ? <section><h4>完整执行流程</h4>{member.instructions ? <ProcedureDocument value={member.instructions} /> : <p>{member.metadataOnly ? "当前目录仅披露 metadata，未签收流程正文；不会回退静态说明。" : "Role Map 未携带流程正文。"}</p>}</section> : null}
    {member.kind === "tool" ? <><DisclosurePath kind="tool" /><section><h4>调用参数</h4><ToolInputContract {...(member.inputSchema ? { schema: member.inputSchema } : {})} /></section><p className="oc-m8-capability-origin">来源：Role Tool · {member.metadataOnly ? "只读目录；未签收执行合同" : member.readOnly ? "只读" : "可能写入"}</p></> : null}
    {member.kind === "mcp" ? <section><h4>MCP 服务边界</h4><p>这是 Role 使用的 MCP server/connection，不是组织树节点。其提供的具体 Tool 仍在 Tools 中披露并标注调用边界。</p></section> : null}
    {member.uses.length ? <section><h4>Uses</h4>{member.uses.map((ref) => <code key={ref}>{ref}</code>)}</section> : null}
    <details><summary>事实来源与引用 · {member.refs.length + member.sources.length}</summary>{member.refs.map((ref) => <code key={ref}>{ref}</code>)}{member.sources.map((source) => <code key={source}>{source}</code>)}</details>
  </article>;
}

function CapabilitySection({ node, view, selectedItem, onSelect }: {
  readonly node: TeamGraphNode;
  readonly view: Exclude<TeamView, "overview">;
  readonly selectedItem: string;
  readonly onSelect: (member: TeamGraphMember) => void;
}) {
  const kind = view === "skills" ? "skill" : view === "mcp" ? "mcp" : "tool";
  const members = node.members.filter((member) => member.kind === kind);
  const selected = members.find((member) => member.objectRef === selectedItem || member.id === selectedItem) ?? members[0];
  return <section className="oc-m8-capability-workspace" aria-label={view}>
    <div className="oc-m8-capability-index">
      <header><span>{view.toUpperCase()}</span><strong>{members.length}</strong></header>
      {members.map((member) => <button type="button" key={member.id} aria-current={member.id === selected?.id || undefined} onClick={() => onSelect(member)}>
        <span>{member.kind}</span><strong>{member.name}</strong><small>{member.description || "未声明能力说明"}</small>
      </button>)}
      {!members.length ? <p>当前范围没有声明 {view === "skills" ? "Skill" : view === "mcp" ? "MCP" : "Tool"}。</p> : null}
    </div>
    {selected ? <MemberDetail member={selected} /> : <aside className="oc-m8-capability-empty"><strong>没有可显示的详情</strong><p>切换 Role 或其他分区继续浏览。</p></aside>}
  </section>;
}

function ObjectOverview({ model, node, onSelect }: { readonly model: TeamGraphModel; readonly node: TeamGraphNode; readonly onSelect: (id: string) => void }) {
  const children = node.childIds.map((id) => model.byId.get(id)).filter((item): item is TeamGraphNode => Boolean(item));
  const value = counts(node);
  const assignable = node.portalRole && "assignable" in node.portalRole ? node.portalRole.assignable : node.kind === "role" && Boolean(node.portalRole);
  const label = node.kind === "team" ? `${node.label} 团队概况` : `${node.label} Role 概况`;
  return <article className="oc-m8-node-detail" aria-label={label}>
    <header><span>{node.kind}</span><h2>{node.label}</h2>{node.kind === "role" ? <strong>{value.skills} Skills · {value.mcp} MCP · {value.tools} Tools</strong> : null}</header>
    <p>{node.description || "未声明路由描述。"}</p>
    {node.kind === "role" ? <section><h3>运行身份</h3><div className="oc-m8-detail-tags">{node.portalRole ? <><small>Profile · {node.portalRole.name}</small><small>{node.portalRole.division}</small><small>Hand · {node.portalRole.hand}</small>{node.portalRole.is_orchestrator ? <small>编排器</small> : null}</> : null}<small>{assignable ? "可分配工作" : "结构 Role"}</small></div></section> : <section><h3>团队范围</h3><p>这里汇总团队的 Role 分布与能力覆盖；选择左侧具体 Role 后，再查看它的 Skills、MCP 和 Tools。</p></section>}
    {children.length ? <section><h3>子 Role · {children.length}</h3><div className="oc-m8-node-buttons">{children.map((child) => <button key={child.id} type="button" onClick={() => onSelect(child.id)}>{child.label}</button>)}</div></section> : null}
    {node.uses.length ? <section><h3>Uses 依赖</h3><div className="oc-m8-detail-tags">{node.uses.map((ref) => <small key={ref}>{ref}</small>)}</div></section> : null}
    {node.instructions ? <details className="oc-m8-node-instructions"><summary>边界与完整说明</summary><ProcedureDocument value={node.instructions} /></details> : null}
    <section><h3>Contexture 地址</h3><div className="oc-m8-node-refs">{node.refs.map((ref) => <code key={ref}>{ref}</code>)}</div></section>
    {node.portalRole && "graph_version" in node.portalRole && node.portalRole.graph_version ? <section><h3>Accepted Profile version</h3><p>Node · {node.portalRole.graph_version.node_id} · Revision · {node.portalRole.graph_version.revision}</p><code>{node.portalRole.graph_version.generation_uuid}</code></section> : null}
  </article>;
}

export function TeamPanorama({ page, route, onNavigate }: { readonly page: SpacePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const roleMap = useQuery(operationsQueries.teamTree());
  const model = useMemo(() => roleMap.data ? buildTeamGraph(roleMap.data, page.team.portal) : null, [page.team.portal, roleMap.data]);
  const query = route.params.q ?? "";
  const requestedItem = route.params.team_item ?? "";
  const itemOwner = requestedItem && model ? model.nodes.find((node) => node.kind === "role" && node.members.some((member) => member.objectRef === requestedItem || member.id === requestedItem)) : undefined;
  const selectedId = model?.byId.has(route.params.team_node ?? "") ? route.params.team_node! : itemOwner?.id ?? model?.rootId ?? "";
  const selected = model?.byId.get(selectedId);
  const invalidManagedSelection = roleMap.data?.schema === "oc.team-tree/2" && (
    Boolean(route.params.team_node && !model?.byId.has(route.params.team_node))
    || Boolean(requestedItem && !model?.nodes.some((node) =>
      node.refs.includes(requestedItem) || node.members.some((member) => member.refs.includes(requestedItem))))
  );
  const requestedView = (route.params.team_view ?? "overview") as TeamView;
  const view: TeamView = selected?.kind === "role" ? requestedView : "overview";
  const projection = useMemo(() => model ? projectTeamGraph(model, query, selectedId) : null, [model, query, selectedId]);
  const select = (id: string) => onNavigate(currentPatch(id === model?.rootId
    ? { team_node: null, team_view: null, team_item: null }
    : { team_node: id, team_item: null }));

  useEffect(() => {
    if (invalidManagedSelection || selected?.kind !== "team" || (!route.params.team_view && !route.params.team_item)) return;
    replacePatch({ team_view: null, team_item: null });
  }, [invalidManagedSelection, route.params.team_item, route.params.team_view, selected?.kind]);

  if (roleMap.isPending) return <section className="oc-m8-state" aria-busy="true"><span>TEAM DIRECTORY</span><h1>正在读取 Team Role 目录</h1></section>;
  if (roleMap.isError) return <section className="oc-m8-state" role="alert"><span>ROLE MAP</span><h1>Team Role 目录不可达</h1><p>{errorText(roleMap.error)}</p><button type="button" onClick={() => void roleMap.refetch()}>重试</button></section>;
  if (invalidManagedSelection) {
    return <section className="oc-m8-state" role="alert"><span>ACCEPTED VERSION REFUSED</span><h1>所选引用不属于当前授权 generation</h1><p>旧 pin 不会被名称或静态 ref 替换；请明确选择当前版本。</p><button type="button" onClick={() => onNavigate(currentPatch({ team_node: null, team_item: null, team_view: null }))}>读取当前授权目录</button></section>;
  }
  if (!model || !projection || !selected) return <section className="oc-m8-state" role="alert"><span>TEAM ROOT</span><h1>当前授权目录中没有 Team 子树</h1><p>不会用其他运行根或静态目录伪造成团队关系。</p></section>;

  const value = counts(selected);
  const sectionItems = [
    { id: "overview", label: "概况", href: currentPatch({ team_view: null, team_item: null }) },
    { id: "skills", label: `Skills ${value.skills}`, href: currentPatch({ team_view: "skills", team_item: null }) },
    { id: "mcp", label: `MCP ${value.mcp}`, href: currentPatch({ team_view: "mcp", team_item: null }) },
    { id: "tools", label: `Tools ${value.tools}`, href: currentPatch({ team_view: "tools", team_item: null }) },
  ];
  return <F4HierarchyBrowser label="Team 角色与能力" state={sourceState(page)} route={{ canonicalHref: "/cockpit?v=map&kind=team", secondarySelectionActive: selected.kind === "role", restorationKey: "team-directory-title" }} onNavigate={onNavigate}
    identity={<TeamIdentity page={page} lens="角色与能力" {...(roleMap.data!.schema === "oc.team-tree/2" ? { snapshot: roleMap.data! } : {})} />}
    tertiaryNavigation={selected.kind === "role" ? <SectionNavigation label={`${selected.label} Role 分区`} current={view} items={sectionItems} onNavigate={onNavigate} /> : undefined}
    toolbar={<div className="oc-m8-graph-tools"><label>搜索 Role 或成员能力<input type="search" value={query} onChange={(event) => replacePatch({ q: event.target.value || null })} placeholder="Role、Skill、MCP、Tool…" /></label><span>{projection.nodes.filter((node) => node.kind === "role").length} / {model.counts.roles} Roles</span></div>}
    secondary={<TeamRoleDirectory model={model} visibleIds={projection.visibleIds} selectedId={selectedId} query={query} onSelect={select} />}
    primary={<div className="oc-m8-directory-primary" id="team-directory-title" tabIndex={-1}>{selected.kind === "team" ? <TeamStatsStrip page={page} model={model} managed={roleMap.data!.schema === "oc.team-tree/2"} /> : null}{view === "overview" ? <ObjectOverview model={model} node={selected} onSelect={select} /> : <CapabilitySection node={selected} view={view} selectedItem={requestedItem} onSelect={(member) => onNavigate(currentPatch({ team_view: member.kind === "skill" ? "skills" : member.kind === "mcp" ? "mcp" : "tools", team_item: member.objectRef ?? member.id }))} />}</div>}
    evidence={<EvidenceFooter observedAt={roleMap.data!.schema === "oc.team-tree/2" ? roleMap.data!.observed_at : page.observed_at} items={[
      { label: "Authority", value: roleMap.data!.schema === "oc.team-tree/2" ? "Accepted Graph · 当前授权 metadata · 只读候选接线" : "Static Role Map · offline artifact" },
      ...(roleMap.data!.schema === "oc.team-tree/2" ? [
        { label: "Generation", value: roleMap.data!.view.generation_uuid },
        { label: "Revision / permission", value: `${roleMap.data!.view.revision} / ${roleMap.data!.view.authority_revision}` },
        { label: "Readiness", value: "metadata only · 非生产激活 / 非执行权限" },
      ] : []),
      { label: "Authorized view digest", value: roleMap.data!.content_digest },
      { label: "Capability bindings", value: String(model.counts.bindings) },
    ]} />} />;
}
