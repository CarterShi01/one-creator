import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { useQuery } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@cockpit/frontend-core";
import type { McpRoleSurface, RoleMapMember, RoleMapRole } from "@oc/contract/role-map";
import { F4HierarchyBrowser } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand } from "@/ui";
import { operationsQueries } from "@/query";

interface FlatRole { readonly role: RoleMapRole; readonly depth: number; readonly ancestors: readonly string[]; }
function flatten(roles: readonly RoleMapRole[], depth = 0, ancestors: readonly string[] = []): FlatRole[] { return roles.flatMap((role) => [{ role, depth, ancestors }, ...flatten(role.roles, depth + 1, [...ancestors, role.ref])]); }
function currentPatch(patch: RoutePatch): string { return patchRoute(window.location.href, patch).href; }
function replacePatch(patch: RoutePatch): void { window.history.replaceState(null, "", currentPatch(patch)); window.dispatchEvent(new Event("cockpit-route-change")); }
function roleText(role: RoleMapRole): string { return [role.ref, role.name, role.description, role.instructions, ...role.uses, ...role.skills.flatMap(memberText), ...role.tools.flatMap(memberText)].join(" ").toLocaleLowerCase(); }
function memberText(member: RoleMapMember): string[] { return [member.ref, member.name, member.description, ...member.uses]; }

function MemberLedger({ title, rows, execution }: { readonly title: string; readonly rows: readonly RoleMapMember[]; readonly execution: McpRoleSurface["execution"] }) {
  if (!rows.length) return null;
  return <section><h3>{title}</h3>{rows.map((row) => <article key={row.ref}><span>{row.kind} · {execution === "disclosure-only" ? "结构披露" : row.read_only ? "只读" : "可调用"}</span><strong>{row.name}</strong><small>{row.ref}</small><p>{row.description || "没有说明"}</p>{row.uses.length ? <code>uses: {row.uses.join(" · ")}</code> : null}</article>)}</section>;
}

export function M8ArchitectureSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = useQuery(operationsQueries.roleMap()); const [search, setSearch] = useState(""); const [limit, setLimit] = useState(250);
  const surfaceId = route.params.role_surface === "runtime" ? "runtime" : "architecture";
  const surface = query.data?.surfaces.find((item) => item.id === surfaceId);
  const rows = useMemo(() => flatten(surface?.roots ?? []), [surface]);
  const needle = search.trim().toLocaleLowerCase();
  const shownRefs = useMemo(() => { if (!needle) return new Set(rows.map((item) => item.role.ref)); const set = new Set<string>(); for (const item of rows) if (roleText(item.role).includes(needle)) { set.add(item.role.ref); item.ancestors.forEach((ref) => set.add(ref)); } return set; }, [rows, needle]);
  const visible = rows.filter((item) => shownRefs.has(item.role.ref));
  const selectedRef = route.params.role_ref ?? rows[0]?.role.ref ?? ""; const selectedRow = rows.find((item) => item.role.ref === selectedRef); const selected = selectedRow?.role;
  const windowed = visible.slice(0, limit); const included = selectedRow && !windowed.includes(selectedRow) ? [...windowed, selectedRow] : windowed;
  useEffect(() => setLimit(250), [surfaceId, needle]);
  if (query.isPending) return <section className="oc-m8-state" aria-busy="true"><span>ARCHITECTURE AUTHORITY</span><h1>正在读取 Role Map</h1></section>;
  if (query.isError) return <section className="oc-m8-state" role="alert"><span>ROLE MAP FAILURE</span><h1>架构声明没有载入</h1><p>{query.error instanceof Error ? query.error.message : "读取失败"}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;
  if (!surface) return <section className="oc-m8-state" role="alert"><span>ROLE SURFACE</span><h1>服务端没有声明这个命令面</h1></section>;
  return <F4HierarchyBrowser label="系统架构" route={{ canonicalHref: "/?v=onboarding&system=map", detailParam: "role_ref", restorationKey: "architecture-title" }}
    identity={<IdentityJudgementBand eyebrow={`System · Architecture / ${surface.id}`} title="Role 架构与运行边界" meta={<span>{surface.counts.role} Role · {surface.counts.skill} Skill · {surface.counts.tool} Tool</span>} judgement={<><strong>{surface.execution === "runtime" ? "这张面允许按声明调用" : "这张面只披露结构，不执行"}</strong><p>{surface.server_ref} · {surface.endpoint}</p></>} />}
    toolbar={<div className="oc-m8-architecture-tools"><nav aria-label="Role 命令面">{query.data!.surfaces.map((item) => <button type="button" key={item.id} aria-current={item.id === surface.id || undefined} onClick={() => replacePatch({ role_surface: item.id === "architecture" ? null : item.id, role_ref: null })}>{item.label}</button>)}</nav><label>搜索 Role、Skill 或 Tool<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></label><span>{visible.length} / {rows.length}</span></div>}
    primary={<section className="oc-m8-role-tree" id="architecture-title" tabIndex={-1} aria-label={`${surface.label} Role 树`}>{included.map((item) => <button type="button" key={item.role.ref} style={{ "--role-depth": item.depth } as CSSProperties} data-ancestor={needle && !roleText(item.role).includes(needle) || undefined} aria-current={item.role.ref === selectedRef || undefined} onClick={() => onNavigate(currentPatch({ role_ref: item.role.ref }))}><i aria-hidden>{item.role.roles.length ? "◇" : "·"}</i><span>{item.role.name}<small>{item.role.ref}</small></span><em>{item.role.skills.length}S · {item.role.tools.length}T</em></button>)}{!visible.length ? <p>没有匹配结果。名称、职责、Skill 和 Tool 都已搜索。</p> : null}{limit < visible.length ? <button type="button" className="oc-m8-load-more" onClick={() => setLimit((value) => value + 250)}>继续载入 250 个</button> : null}</section>}
    detail={selected ? <article className="oc-m8-role-detail"><span>{selected.ref}</span><h2>{selected.name}</h2><p>{selected.description || "未声明职责。"}</p><section><h3>边界与说明</h3><p>{selected.instructions || "未声明额外边界。"}</p></section><section className="oc-m8-role-path"><h3>当前路径</h3>{[...(selectedRow?.ancestors ?? []), selected.ref].map((ref, index) => <span key={ref}>{index ? "→" : "ROOT"} {ref}</span>)}</section>{selected.uses.length ? <section><h3>Uses</h3>{selected.uses.map((ref) => <button type="button" key={ref} onClick={() => rows.some((item) => item.role.ref === ref) && onNavigate(currentPatch({ role_ref: ref }))}>{ref}</button>)}</section> : null}{selected.roles.length ? <section className="oc-m8-role-neighbours"><h3>子 Role</h3>{selected.roles.map((role) => <button type="button" key={role.ref} onClick={() => onNavigate(currentPatch({ role_ref: role.ref }))}>{selected.name}<i>→</i>{role.name}</button>)}</section> : null}<MemberLedger title="Skills" rows={selected.skills} execution={surface.execution} /><MemberLedger title="Tools" rows={selected.tools} execution={surface.execution} /><section><h3>事实来源</h3>{selected.sources.map((source) => <article key={`${source.key}:${source.source}`}><strong>{source.key} · {source.owner}</strong><small>{source.classification}</small><code>{source.source}</code></article>)}</section></article> : <aside className="oc-m8-node-detail" role="alert"><h2>Role 深链失效</h2><p>{selectedRef}</p><button type="button" onClick={() => onNavigate(currentPatch({ role_ref: null }))}>清除定位</button></aside>}
    evidence={<EvidenceFooter items={[{ label: "Digest", value: query.data!.content_digest }, { label: "Authority", value: "MCP Role Map declaration" }, { label: "Window", value: `${Math.min(limit, visible.length)} / ${visible.length}` }]} />} />;
}
