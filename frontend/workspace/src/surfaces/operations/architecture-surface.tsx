import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@frontend/frontend-core";
import {
  catalogAuthoredInstructions,
  catalogByRef,
  catalogChildren,
  catalogInstructions,
  catalogRoots,
  catalogSearchText,
  catalogSources,
  type ContextureMemberSlot,
  type ContextureNodeCatalogV1,
  type ContextureNodeDescriptorV1,
  type McpRoleSurface,
} from "@oc/contract/role-map";
import { F4HierarchyBrowser } from "@/floorplans";
import { AccessibleTree, EvidenceFooter, IdentityBand, ViewNavigation, type AccessibleTreeRow } from "@/ui";
import { operationsQueries } from "@/query";
import { useWorkspaceUi } from "@/state";
import { DiagnosticsTabs, diagnosticsHref } from "@/surfaces/system/diagnostics-tabs";
import { DisclosurePath, ProcedureDocument, ToolInputContract } from "./capability-detail";

interface FlatRole {
  readonly role: ContextureNodeDescriptorV1;
  readonly depth: number;
  readonly ancestors: readonly string[];
  readonly slot?: ContextureMemberSlot;
}

interface SelectedMember {
  readonly member: ContextureNodeDescriptorV1 & { readonly kind: "skill" | "tool" };
  readonly owner: FlatRole;
}

function flatten(catalog: ContextureNodeCatalogV1): FlatRole[] {
  const rows: FlatRole[] = [];
  const visit = (role: ContextureNodeDescriptorV1, depth: number, ancestors: readonly string[], slot?: ContextureMemberSlot): void => {
    rows.push({ role, depth, ancestors, ...(slot ? { slot } : {}) });
    const slots = new Map(role.members.map((member) => [member.ref, member.slot]));
    for (const child of catalogChildren(catalog, role.ref, { kind: "role" })) {
      visit(child, depth + 1, [...ancestors, role.ref], slots.get(child.ref));
    }
  };
  for (const root of catalogRoots(catalog)) if (root.kind === "role") visit(root, 0, []);
  return rows;
}

function currentPatch(patch: RoutePatch): string { return patchRoute(window.location.href, patch).href; }

function roleText(catalog: ContextureNodeCatalogV1, role: ContextureNodeDescriptorV1): string {
  const members = catalogChildren(catalog, role.ref).filter((node) => node.kind !== "role");
  return [catalogSearchText(role), ...members.map(catalogSearchText)].join(" ");
}

function findMember(catalog: ContextureNodeCatalogV1, rows: readonly FlatRole[], ref: string): SelectedMember | undefined {
  const member = catalogByRef(catalog).get(ref);
  if (!member || member.kind === "role" || !member.parent_ref) return undefined;
  const owner = rows.find((item) => item.role.ref === member.parent_ref);
  return owner ? { member: member as ContextureNodeDescriptorV1 & { readonly kind: "skill" | "tool" }, owner } : undefined;
}

function RoutingDescription({ value, noun }: { readonly value: string; readonly noun: string }) {
  return <section className="oc-m8-architecture-description"><span>ROUTING DESCRIPTION · 路由说明</span><h3>{noun} description</h3><p>{value || `${noun} 未声明用于路由的 description。`}</p></section>;
}

function MemberLedger({ title, rows, execution, selectedRef, onSelect }: { readonly title: string; readonly rows: readonly ContextureNodeDescriptorV1[]; readonly execution: McpRoleSurface["execution"]; readonly selectedRef: string; readonly onSelect: (ref: string) => void }) {
  if (!rows.length) return null;
  return <section><h3>{title}</h3>{rows.map((row) => {
    const toolStatus = row.tool?.execution_available ? row.tool.read_only ? "只读" : "可调用" : "无执行合同";
    return <button type="button" className="oc-m8-member-ledger-row" aria-current={row.ref === selectedRef || undefined} key={row.ref} onClick={() => onSelect(row.ref)}><span>{row.kind} · {execution === "disclosure-only" ? "结构披露" : row.kind === "tool" ? toolStatus : "模型执行"}</span><strong>{row.presentation?.title ?? row.name}</strong><small>{row.ref}</small><p>{row.description || "未声明 description"}</p><em>打开节点详情 →</em></button>;
  })}</section>;
}

function SourceLedger({ node }: { readonly node: ContextureNodeDescriptorV1 }) {
  const sources = catalogSources(node);
  if (!sources.length) return null;
  return <section><h3>事实来源</h3>{sources.map((source) => <article key={`${source.key}:${source.source}`}><strong>{source.key} · {source.owner}</strong><small>{source.classification}</small><code>{source.source}</code></article>)}</section>;
}

function RoleDetail({ selected, selectedRow, rows, surface, selectedRef, onNavigate }: { readonly selected: ContextureNodeDescriptorV1; readonly selectedRow: FlatRole; readonly rows: readonly FlatRole[]; readonly surface: McpRoleSurface; readonly selectedRef: string; readonly onNavigate: (href: string) => void }) {
  const children = catalogChildren(surface.catalog, selected.ref, { kind: "role" });
  const skills = catalogChildren(surface.catalog, selected.ref, { kind: "skill" });
  const tools = catalogChildren(surface.catalog, selected.ref, { kind: "tool" });
  const effective = catalogInstructions(selected);
  const authored = catalogAuthoredInstructions(selected);
  return <article className="oc-m8-role-detail"><span>{selected.ref}</span><h2>{selected.presentation?.title ?? selected.name}</h2><RoutingDescription noun="Role" value={selected.presentation?.description ?? selected.description} /><section><h3>Effective instructions · 有效边界</h3><p>{effective || "未声明额外边界。"}</p>{authored !== effective ? <details><summary>查看 authored instructions</summary><pre><code>{authored}</code></pre></details> : null}</section><section className="oc-m8-role-path"><h3>当前路径</h3>{[...selectedRow.ancestors, selected.ref].map((ref, index) => <span key={ref}>{index ? "→" : "ROOT"} {ref}</span>)}</section>{selected.uses.length ? <section><h3>Uses</h3>{selected.uses.map((ref) => <button type="button" key={ref} onClick={() => rows.some((item) => item.role.ref === ref) && onNavigate(currentPatch({ role_ref: ref }))}>{ref}</button>)}</section> : null}{children.length ? <section className="oc-m8-role-neighbours"><h3>子 Role 与 process Role</h3>{children.map((role) => <button type="button" key={role.ref} onClick={() => onNavigate(currentPatch({ role_ref: role.ref }))}>{selected.name}<i>→</i>{role.presentation?.title ?? role.name}</button>)}</section> : null}<MemberLedger title="Skills" rows={skills} execution={surface.execution} selectedRef={selectedRef} onSelect={(ref) => onNavigate(currentPatch({ role_ref: ref }))} /><MemberLedger title="Tools" rows={tools} execution={surface.execution} selectedRef={selectedRef} onSelect={(ref) => onNavigate(currentPatch({ role_ref: ref }))} /><SourceLedger node={selected} /></article>;
}

function MemberDetail({ selected, onNavigate }: { readonly selected: SelectedMember; readonly onNavigate: (href: string) => void }) {
  const { member, owner } = selected;
  const instructions = catalogInstructions(member);
  const tool = member.tool;
  const status = member.kind === "tool" ? tool?.execution_available ? tool.read_only ? "只读" : "可能写入" : "结构披露，无执行合同" : "模型执行";
  return <article className="oc-m8-role-detail oc-m8-architecture-member-detail"><span>{member.ref}</span><header><small>{member.kind} · {status}</small><h2>{member.presentation?.title ?? member.name}</h2></header><RoutingDescription noun={member.kind === "skill" ? "Skill" : "Tool"} value={member.presentation?.description ?? member.description} /><DisclosurePath kind={member.kind} /><section className="oc-m8-role-path"><h3>归属路径</h3>{[...owner.ancestors, owner.role.ref, member.ref].map((ref, index) => <span key={ref}>{index ? "→" : "ROOT"} {ref}</span>)}</section>{member.kind === "skill" ? <section className="oc-m8-architecture-procedure"><h3>完整执行流程 · effective instructions</h3>{instructions ? <ProcedureDocument value={instructions} /> : <p>Catalog 未携带流程正文。</p>}</section> : <section><h3>调用参数 · input_schema</h3>{tool?.execution_available ? <ToolInputContract {...(tool.input_schema ? { schema: tool.input_schema } : {})} /> : <p>这个命令面只做结构披露，不发布可执行 schema。</p>}</section>}{member.uses.length ? <section><h3>Uses · 依赖能力</h3>{member.uses.map((ref) => <code key={ref}>{ref}</code>)}</section> : null}<section><h3>归属 Role</h3><button type="button" onClick={() => onNavigate(currentPatch({ role_ref: owner.role.ref }))}>{owner.role.presentation?.title ?? owner.role.name} →</button></section><SourceLedger node={member} /></article>;
}

export function M8ArchitectureSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = useQuery(operationsQueries.roleMap());
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(250);
  const expandedIds = useWorkspaceUi((state) => state.expandedNodeIds);
  const setExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const surfaceId = route.params.role_surface === "runtime" ? "runtime" : "architecture";
  const surface = query.data?.surfaces.find((item) => item.id === surfaceId);
  const rows = useMemo(() => surface ? flatten(surface.catalog) : [], [surface]);
  const needle = search.trim().toLocaleLowerCase();
  const shownRefs = useMemo(() => {
    if (!needle) return new Set(rows.map((item) => item.role.ref));
    const set = new Set<string>();
    if (!surface) return set;
    for (const item of rows) if (roleText(surface.catalog, item.role).includes(needle)) { set.add(item.role.ref); item.ancestors.forEach((ref) => set.add(ref)); }
    return set;
  }, [rows, needle, surface]);
  const visible = rows.filter((item) => shownRefs.has(item.role.ref));
  const selectedRef = route.params.role_ref ?? rows[0]?.role.ref ?? "";
  const selectedRow = rows.find((item) => item.role.ref === selectedRef);
  const selectedMember = surface ? findMember(surface.catalog, rows, selectedRef) : undefined;
  const ownerRow = selectedMember?.owner;
  const windowed = visible.slice(0, limit);
  const selectedListRow = selectedRow ?? ownerRow;
  const included = selectedListRow && !windowed.includes(selectedListRow) ? [...windowed, selectedListRow] : windowed;
  useEffect(() => setLimit(250), [surfaceId, needle]);
  useEffect(() => { for (const ref of selectedListRow?.ancestors ?? []) setExpanded(`architecture:${ref}`, true); }, [selectedListRow, setExpanded]);
  const tabs = <DiagnosticsTabs current="architecture" onNavigate={onNavigate} />;
  if (query.isPending) return <>{tabs}<section className="oc-m8-state" aria-busy="true"><h1>正在读取 Role Map</h1></section></>;
  if ((query.isError && query.data === undefined)) return <>{tabs}<section className="oc-m8-state" role="alert"><h1>架构声明没有载入</h1><p>{query.error instanceof Error ? query.error.message : "读取失败"}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section></>;
  if (!surface) return <>{tabs}<section className="oc-m8-state" role="alert"><h1>服务端没有声明这个命令面</h1></section></>;
  const hasSelection = Boolean(route.params.role_ref);
  const treeRows: AccessibleTreeRow[] = included.filter((item) => needle || item.ancestors.every((ref) => expandedIds.has(`architecture:${ref}`))).map((item) => {
    const children = catalogChildren(surface.catalog, item.role.ref, { kind: "role" });
    const skills = catalogChildren(surface.catalog, item.role.ref, { kind: "skill" });
    const tools = catalogChildren(surface.catalog, item.role.ref, { kind: "tool" });
    const slot = item.slot && item.slot !== "child" ? `${item.slot} · ` : "";
    return { id: item.role.ref, depth: item.depth, label: item.role.presentation?.title ?? item.role.name, secondary: item.role.ref, expandable: children.length > 0, expanded: children.length ? expandedIds.has(`architecture:${item.role.ref}`) : false, selected: item.role.ref === (selectedRow ?? ownerRow)?.role.ref, icon: children.length ? "◇" : "·", metadata: `${slot}${skills.length}S · ${tools.length}T` };
  });
  const detail = selectedRow ? <RoleDetail selected={selectedRow.role} selectedRow={selectedRow} rows={rows} surface={surface} selectedRef={selectedRef} onNavigate={onNavigate} /> : selectedMember ? <MemberDetail selected={selectedMember} onNavigate={onNavigate} /> : <aside className="oc-m8-node-detail" role="alert"><h2>节点深链失效</h2><p>{selectedRef}</p><button type="button" onClick={() => onNavigate(currentPatch({ role_ref: null }))}>清除定位</button></aside>;
  return <F4HierarchyBrowser label="系统架构" route={{ canonicalHref: diagnosticsHref("architecture"), detailParam: "role_ref", detailPresentation: "split", detailPersistent: true, selectionActive: hasSelection, restorationKey: "architecture-title" }} identity={<IdentityBand eyebrow={`System · Architecture / ${surface.id}`} title="Role 架构与运行边界" meta={<span>{surface.catalog.counts.role} Role · {surface.catalog.counts.skill} Skill · {surface.catalog.counts.tool} Tool</span>} />} tertiaryNavigation={<>{tabs}<ViewNavigation label="架构工作视角" current={surface.id} onNavigate={onNavigate} items={query.data!.surfaces.map((item) => ({ id: item.id, label: item.id === "architecture" ? "声明架构" : "运行命令面", href: item.id === "architecture" ? diagnosticsHref("architecture") : `${diagnosticsHref("architecture")}&role_surface=${item.id}` }))} /></>} toolbar={<div className="oc-m8-architecture-tools"><label>搜索 Role、Skill 或 Tool<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label><span>{visible.length} / {rows.length}</span></div>} primary={<section className="oc-m8-role-tree" id="architecture-title" tabIndex={-1}>{treeRows.length ? <AccessibleTree rows={treeRows} label={`${surface.label} Role 树`} onSelect={(ref) => onNavigate(currentPatch({ role_ref: ref }))} onToggle={(ref, expanded) => setExpanded(`architecture:${ref}`, expanded)} /> : <p>没有匹配结果。名称、description、instructions、Skill 和 Tool 都已搜索。</p>}{limit < visible.length ? <button type="button" className="oc-m8-load-more" onClick={() => setLimit((value) => value + 250)}>继续载入 250 个</button> : null}</section>} detail={detail} evidence={<EvidenceFooter items={[{ label: "Digest", value: query.data!.content_digest }, { label: "Catalog", value: surface.catalog.content_digest }, { label: "Authority", value: "Contexture Node Catalog" }, { label: "Window", value: `${Math.min(limit, visible.length)} / ${visible.length}` }]} />} />;
}
