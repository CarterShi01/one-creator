import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@cockpit/frontend-core";
import type { McpRoleSurface, RoleMapMember, RoleMapRole } from "@oc/contract/role-map";
import { F4HierarchyBrowser } from "@/floorplans";
import { AccessibleTree, EvidenceFooter, IdentityBand, ViewNavigation, type AccessibleTreeRow } from "@/ui";
import { operationsQueries } from "@/query";
import { useWorkspaceUi } from "@/state";
import { DisclosurePath, ProcedureDocument, ToolInputContract } from "./capability-detail";

interface FlatRole { readonly role: RoleMapRole; readonly depth: number; readonly ancestors: readonly string[]; }
interface SelectedMember { readonly member: RoleMapMember; readonly owner: FlatRole; }

function flatten(roles: readonly RoleMapRole[], depth = 0, ancestors: readonly string[] = []): FlatRole[] {
  return roles.flatMap((role) => [{ role, depth, ancestors }, ...flatten(role.roles, depth + 1, [...ancestors, role.ref])]);
}

function currentPatch(patch: RoutePatch): string { return patchRoute(window.location.href, patch).href; }
function memberText(member: RoleMapMember): string[] { return [member.ref, member.name, member.description, member.instructions ?? "", ...member.uses]; }
function roleText(role: RoleMapRole): string { return [role.ref, role.name, role.description, role.instructions, ...role.uses, ...role.skills.flatMap(memberText), ...role.tools.flatMap(memberText)].join(" ").toLocaleLowerCase(); }

function findMember(rows: readonly FlatRole[], ref: string): SelectedMember | undefined {
  for (const owner of rows) {
    const member = [...owner.role.skills, ...owner.role.tools].find((item) => item.ref === ref);
    if (member) return { member, owner };
  }
  return undefined;
}

function RoutingDescription({ value, noun }: { readonly value: string; readonly noun: string }) {
  return <section className="oc-m8-architecture-description"><span>ROUTING DESCRIPTION · 路由说明</span><h3>{noun} description</h3><p>{value || `${noun} 未声明用于路由的 description。`}</p></section>;
}

function MemberLedger({ title, rows, execution, selectedRef, onSelect }: { readonly title: string; readonly rows: readonly RoleMapMember[]; readonly execution: McpRoleSurface["execution"]; readonly selectedRef: string; readonly onSelect: (ref: string) => void }) {
  if (!rows.length) return null;
  return <section><h3>{title}</h3>{rows.map((row) => <button type="button" className="oc-m8-member-ledger-row" aria-current={row.ref === selectedRef || undefined} key={row.ref} onClick={() => onSelect(row.ref)}><span>{row.kind} · {execution === "disclosure-only" ? "结构披露" : row.read_only ? "只读" : "可调用"}</span><strong>{row.name}</strong><small>{row.ref}</small><p>{row.description || "未声明 description"}</p><em>打开节点详情 →</em></button>)}</section>;
}

function RoleDetail({ selected, selectedRow, rows, surface, selectedRef, onNavigate }: { readonly selected: RoleMapRole; readonly selectedRow: FlatRole; readonly rows: readonly FlatRole[]; readonly surface: McpRoleSurface; readonly selectedRef: string; readonly onNavigate: (href: string) => void }) {
  return <article className="oc-m8-role-detail"><span>{selected.ref}</span><h2>{selected.name}</h2><RoutingDescription noun="Role" value={selected.description} /><section><h3>边界与说明</h3><p>{selected.instructions || "未声明额外边界。"}</p></section><section className="oc-m8-role-path"><h3>当前路径</h3>{[...selectedRow.ancestors, selected.ref].map((ref, index) => <span key={ref}>{index ? "→" : "ROOT"} {ref}</span>)}</section>{selected.uses.length ? <section><h3>Uses</h3>{selected.uses.map((ref) => <button type="button" key={ref} onClick={() => rows.some((item) => item.role.ref === ref) && onNavigate(currentPatch({ role_ref: ref }))}>{ref}</button>)}</section> : null}{selected.roles.length ? <section className="oc-m8-role-neighbours"><h3>子 Role</h3>{selected.roles.map((role) => <button type="button" key={role.ref} onClick={() => onNavigate(currentPatch({ role_ref: role.ref }))}>{selected.name}<i>→</i>{role.name}</button>)}</section> : null}<MemberLedger title="Skills" rows={selected.skills} execution={surface.execution} selectedRef={selectedRef} onSelect={(ref) => onNavigate(currentPatch({ role_ref: ref }))} /><MemberLedger title="Tools" rows={selected.tools} execution={surface.execution} selectedRef={selectedRef} onSelect={(ref) => onNavigate(currentPatch({ role_ref: ref }))} /><section><h3>事实来源</h3>{selected.sources.map((source) => <article key={`${source.key}:${source.source}`}><strong>{source.key} · {source.owner}</strong><small>{source.classification}</small><code>{source.source}</code></article>)}</section></article>;
}

function MemberDetail({ selected, surface, onNavigate }: { readonly selected: SelectedMember; readonly surface: McpRoleSurface; readonly onNavigate: (href: string) => void }) {
  const { member, owner } = selected;
  return <article className="oc-m8-role-detail oc-m8-architecture-member-detail"><span>{member.ref}</span><header><small>{member.kind} · {surface.execution === "disclosure-only" ? "结构披露" : member.kind === "tool" ? member.read_only ? "只读" : "可能写入" : "模型执行"}</small><h2>{member.name}</h2></header><RoutingDescription noun={member.kind === "skill" ? "Skill" : "Tool"} value={member.description} /><DisclosurePath kind={member.kind} /><section className="oc-m8-role-path"><h3>归属路径</h3>{[...owner.ancestors, owner.role.ref, member.ref].map((ref, index) => <span key={ref}>{index ? "→" : "ROOT"} {ref}</span>)}</section>{member.kind === "skill" ? <section className="oc-m8-architecture-procedure"><h3>完整执行流程 · instructions</h3>{member.instructions ? <ProcedureDocument value={member.instructions} /> : <p>Role Map 未携带流程正文。</p>}</section> : <section><h3>调用参数 · input_schema</h3>{surface.execution === "runtime" ? <ToolInputContract {...(member.input_schema ? { schema: member.input_schema } : {})} /> : <p>这个命令面只做结构披露，不发布可执行 schema。</p>}</section>}{member.uses.length ? <section><h3>Uses · 依赖能力</h3>{member.uses.map((ref) => <code key={ref}>{ref}</code>)}</section> : null}<section><h3>归属 Role</h3><button type="button" onClick={() => onNavigate(currentPatch({ role_ref: owner.role.ref }))}>{owner.role.name} →</button></section>{member.sources?.length ? <section><h3>事实来源</h3>{member.sources.map((source) => <article key={`${source.key}:${source.source}`}><strong>{source.key} · {source.owner}</strong><small>{source.classification}</small><code>{source.source}</code></article>)}</section> : null}</article>;
}

export function M8ArchitectureSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = useQuery(operationsQueries.roleMap());
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(250);
  const expandedIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const surfaceId = route.params.role_surface === "runtime" ? "runtime" : "architecture";
  const surface = query.data?.surfaces.find((item) => item.id === surfaceId);
  const rows = useMemo(() => flatten(surface?.roots ?? []), [surface]);
  const needle = search.trim().toLocaleLowerCase();
  const shownRefs = useMemo(() => {
    if (!needle) return new Set(rows.map((item) => item.role.ref));
    const set = new Set<string>();
    for (const item of rows) if (roleText(item.role).includes(needle)) { set.add(item.role.ref); item.ancestors.forEach((ref) => set.add(ref)); }
    return set;
  }, [rows, needle]);
  const visible = rows.filter((item) => shownRefs.has(item.role.ref));
  const selectedRef = route.params.role_ref ?? rows[0]?.role.ref ?? "";
  const selectedRow = rows.find((item) => item.role.ref === selectedRef);
  const selectedMember = findMember(rows, selectedRef);
  const ownerRow = selectedMember?.owner;
  const windowed = visible.slice(0, limit);
  const selectedListRow = selectedRow ?? ownerRow;
  const included = selectedListRow && !windowed.includes(selectedListRow) ? [...windowed, selectedListRow] : windowed;
  useEffect(() => setLimit(250), [surfaceId, needle]);
  useEffect(() => {
    for (const ref of selectedListRow?.ancestors ?? []) setExpanded(`architecture:${ref}`, true);
  }, [selectedListRow, setExpanded]);
  if (query.isPending) return <section className="oc-m8-state" aria-busy="true"><span>ARCHITECTURE AUTHORITY</span><h1>正在读取 Role Map</h1></section>;
  if (query.isError) return <section className="oc-m8-state" role="alert"><span>ROLE MAP FAILURE</span><h1>架构声明没有载入</h1><p>{query.error instanceof Error ? query.error.message : "读取失败"}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;
  if (!surface) return <section className="oc-m8-state" role="alert"><span>ROLE SURFACE</span><h1>服务端没有声明这个命令面</h1></section>;
  const hasSelection = Boolean(route.params.role_ref);
  const treeRows: AccessibleTreeRow[] = included.filter((item) => needle || item.ancestors.every((ref) => expandedIds.has(`architecture:${ref}`))).map((item) => ({
    id: item.role.ref,
    depth: item.depth,
    label: item.role.name,
    secondary: item.role.ref,
    expandable: item.role.roles.length > 0,
    expanded: item.role.roles.length ? expandedIds.has(`architecture:${item.role.ref}`) : false,
    selected: item.role.ref === (selectedRow ?? ownerRow)?.role.ref,
    icon: item.role.roles.length ? "◇" : "·",
    metadata: `${item.role.skills.length}S · ${item.role.tools.length}T`,
  }));
  const detail = selectedRow ? <RoleDetail selected={selectedRow.role} selectedRow={selectedRow} rows={rows} surface={surface} selectedRef={selectedRef} onNavigate={onNavigate} />
    : selectedMember ? <MemberDetail selected={selectedMember} surface={surface} onNavigate={onNavigate} />
      : <aside className="oc-m8-node-detail" role="alert"><h2>节点深链失效</h2><p>{selectedRef}</p><button type="button" onClick={() => onNavigate(currentPatch({ role_ref: null }))}>清除定位</button></aside>;
  return <F4HierarchyBrowser label="空间架构" route={{ canonicalHref: "/cockpit?v=map&kind=architecture", detailParam: "role_ref", detailPresentation: "split", detailPersistent: true, selectionActive: hasSelection, restorationKey: "architecture-title" }}
    identity={<IdentityBand eyebrow={`Space · Architecture / ${surface.id}`} title="Role 架构与运行边界" meta={<span>{surface.counts.role} Role · {surface.counts.skill} Skill · {surface.counts.tool} Tool</span>} />}
    tertiaryNavigation={<ViewNavigation label="空间架构工作视角" current={surface.id} onNavigate={onNavigate} items={query.data!.surfaces.map((item) => ({ id: item.id, label: item.id === "architecture" ? "声明架构" : "运行命令面", href: item.id === "architecture" ? "/cockpit?v=map&kind=architecture" : `/cockpit?v=map&kind=architecture&role_surface=${item.id}` }))} />}
    toolbar={<div className="oc-m8-architecture-tools"><label>搜索 Role、Skill 或 Tool<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label><span>{visible.length} / {rows.length}</span></div>}
    primary={<section className="oc-m8-role-tree" id="architecture-title" tabIndex={-1}>{treeRows.length ? <AccessibleTree rows={treeRows} label={`${surface.label} Role 树`} onSelect={(ref) => onNavigate(currentPatch({ role_ref: ref }))} onToggle={(ref, expanded) => setExpanded(`architecture:${ref}`, expanded)} /> : <p>没有匹配结果。名称、description、instructions、Skill 和 Tool 都已搜索。</p>}{limit < visible.length ? <button type="button" className="oc-m8-load-more" onClick={() => setLimit((value) => value + 250)}>继续载入 250 个</button> : null}</section>}
    detail={detail}
    evidence={<EvidenceFooter items={[{ label: "Digest", value: query.data!.content_digest }, { label: "Authority", value: "MCP Role Map declaration" }, { label: "Window", value: `${Math.min(limit, visible.length)} / ${visible.length}` }]} />} />;
}
