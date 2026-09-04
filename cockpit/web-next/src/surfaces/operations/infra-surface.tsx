import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@cockpit/frontend-core";
import type { InfraCapability, InfraGroup } from "@oc/contract/cockpit";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand } from "@/ui";
import { spaceQueries } from "@/query";

interface InfraRow extends InfraCapability { readonly bucket: string; }
type InfraAxis = "bucket" | "layer" | "gap" | "backing";
type Gap = "absent" | "broken" | "unverified" | "unrecoverable";

const axisRows: readonly [InfraAxis, string, string][] = [
  ["bucket", "能力桶", "我手上有什么"], ["layer", "拓扑层", "它落在哪一层"],
  ["gap", "缺口", "哪张牌不能信"], ["backing", "承载", "能力靠什么活着"],
];
const layerLabel: Record<string, string> = { host: "L0 宿主", compose: "L1 容器栈", "in-container": "L2 容器内", "remote-node": "L3 跨机节点", "data-store": "L4 数据" };
const gapLabel: Record<Gap, string> = { absent: "声明但不在手", broken: "在手但故障", unverified: "没有断言", unrecoverable: "承重但不可恢复" };
const healthLabel: Record<string, string> = { ok: "正常", red: "故障", skip: "未检", unknown: "未知" };

function flatten(groups: readonly InfraGroup[]): InfraRow[] { return groups.flatMap((group) => group.items.map((item) => ({ ...item, bucket: group.category }))); }
function gaps(row: InfraRow): Gap[] { const out: Gap[] = []; if (!row.presence) out.push("absent"); if (row.health === "red") out.push("broken"); if (!row.expectations.length) out.push("unverified"); if (row.critical && !row.recover_how) out.push("unrecoverable"); return out; }
function severity(row: InfraRow): number { return row.health === "red" ? row.critical ? 4 : 3 : row.critical && (!row.presence || !row.expectations.length) ? 2 : row.health === "unknown" ? 1 : 0; }
function match(row: InfraRow, query: string): boolean { const q = query.trim().toLocaleLowerCase(); return !q || `${row.name} ${row.title ?? ""} ${row.description ?? ""} ${row.bucket} ${row.layer} ${row.domain ?? ""} ${row.declared_in ?? ""}`.toLocaleLowerCase().includes(q); }
function currentPatch(patch: RoutePatch): string { return patchRoute(window.location.href, patch).href; }
function replacePatch(patch: RoutePatch): void { window.history.replaceState(null, "", currentPatch(patch)); window.dispatchEvent(new Event("cockpit-route-change")); }
function pushHref(href: string): void { window.history.pushState(null, "", href); window.dispatchEvent(new Event("cockpit-route-change")); }

function InfraTabs({ current }: { readonly current: InfraAxis }) {
  return <nav className="oc-m8-tabs" aria-label="基础设施观察轴">{axisRows.map(([axis, label, hint]) => { const href = axis === "bucket" ? "/?v=map&kind=infra" : `/?v=map&kind=infra&axis=${axis}`; return <a key={axis} href={href} aria-current={axis === current ? "page" : undefined} onClick={(event) => { event.preventDefault(); pushHref(href); }}><span>{label}</span><small>{hint}</small></a>; })}</nav>;
}

function groupFor(row: InfraRow, axis: InfraAxis): string {
  if (axis === "bucket") return row.bucket;
  if (axis === "layer") return layerLabel[row.layer] ?? row.layer;
  if (axis === "gap") return gaps(row).map((gap) => gapLabel[gap]).join(" · ") || "无已知缺口";
  return row.impacted_capabilities.join(" · ") || "未绑定能力";
}

function InfraDetail({ row }: { readonly row: InfraRow | undefined }) {
  if (!row) return <aside className="oc-m8-node-detail"><span>INFRA OBJECT</span><h2>选择一个基础设施对象</h2><p>详情会显示声明、断言、波及面和恢复路径。</p></aside>;
  return <aside className="oc-m8-infra-detail"><span>{row.bucket} · {layerLabel[row.layer] ?? row.layer}</span><h2>{row.title ?? row.name}</h2><p>{row.description || "没有对象说明。"}</p><dl><div><dt>Presence</dt><dd>{row.presence ? "在手" : "缺失"}</dd></div><div><dt>Health</dt><dd data-health={row.health}>{healthLabel[row.health]}</dd></div><div><dt>Critical</dt><dd>{row.critical ? "承重" : "非承重"}</dd></div><div><dt>Declared</dt><dd>{row.declared_in ?? "未声明来源"}</dd></div></dl><section><h3>断言 · {row.expectations.length}</h3>{row.expectations.length ? row.expectations.map((item) => <article key={item.name} data-health={item.state}><strong>{item.name}</strong><span>{item.state} · {item.severity}</span><p>{item.detail}</p></article>) : <p>没有任何断言看着它；这不是健康证据。</p>}</section><section><h3>波及能力</h3><p>{row.impacted_capabilities.join(" · ") || "未声明"}</p></section><section><h3>恢复路径</h3><p>{row.recover_how || (row.critical ? "承重但没有声明恢复方法。" : "未声明")}</p></section></aside>;
}

export function M8InfraSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery(spaceQueries.page());
  const axis = (axisRows.some(([item]) => item === route.params.axis) ? route.params.axis : "bucket") as InfraAxis;
  const query = route.params.q ?? ""; const bucket = route.params.bucket ?? ""; const selectedId = (route.params.obj ?? "").replace(/^infra:/, "");
  const objectPage = useQuery({ ...spaceQueries.resource("infra", selectedId), enabled: Boolean(selectedId) });
  const [limit, setLimit] = useState(250); useEffect(() => setLimit(250), [axis, query, bucket]);
  const rows = useMemo(() => flatten(page.data?.infra ?? []), [page.data?.infra]);
  const filtered = useMemo(() => rows.filter((row) => match(row, query) && (!bucket || row.bucket === bucket)).sort((a, b) => severity(b) - severity(a) || groupFor(a, axis).localeCompare(groupFor(b, axis)) || a.name.localeCompare(b.name)), [rows, query, bucket, axis]);
  const selectedRows = objectPage.data ? flatten(objectPage.data.infra) : rows;
  const selected = selectedRows.find((row) => row.name === selectedId);
  if (page.isPending) return <section className="oc-m8-state" aria-busy="true"><span>INFRA COMPOSITION</span><h1>正在读取承重路径</h1></section>;
  if (page.isError) return <section className="oc-m8-state" role="alert"><span>INFRA FAILURE</span><h1>基础设施目录没有到达</h1><p>{page.error instanceof Error ? page.error.message : "读取失败"}</p><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const source = page.data.sources.infra; if (!source?.ok && !rows.length) return <section className="oc-m8-state" role="alert"><span>INFRA UNAVAILABLE</span><h1>目录来源不可用</h1><p>{source?.detail ?? "Authority 没有返回任何可确认对象。"}</p><button type="button" onClick={() => void page.refetch()}>重试</button></section>;
  const exceptions = rows.filter((row) => severity(row) > 0).slice(0, 6);
  const buckets = [...new Set(rows.map((row) => row.bucket))];
  return <F5DenseOperations label="基础设施控制台" state={!source?.ok ? "partial" : "normal"} route={{ canonicalHref: "/?v=map&kind=infra", detailParam: "obj", restorationKey: "infra-title" }}
    identity={<><IdentityJudgementBand eyebrow={`Space · Infra / ${axis}`} title="基础设施承重图" meta={<span>{rows.length} 个声明对象 · {exceptions.length} 个优先异常</span>} judgement={<><strong>{exceptions[0] ? `先处理 ${exceptions[0].title ?? exceptions[0].name}` : "当前没有已知承重异常"}</strong><p>异常按严重度与波及能力排序，不按名字排序。</p></>} /><InfraTabs current={axis} /></>}
    toolbar={<div className="oc-m8-infra-tools"><label>搜索对象<input type="search" value={query} onChange={(event) => replacePatch({ q: event.target.value || null })} placeholder="名称、层、声明来源…" /></label><label>能力桶<select value={bucket} onChange={(event) => replacePatch({ bucket: event.target.value || null })}><option value="">全部</option>{buckets.map((item) => <option value={item} key={item}>{item}</option>)}</select></label><span>{filtered.length} / {rows.length}</span></div>}
    primary={<div className="oc-m8-infra" id="infra-title" tabIndex={-1}>{exceptions.length ? <section className="oc-m8-exception-band" aria-label="基础设施异常带">{exceptions.map((row) => <button type="button" key={row.name} onClick={() => onNavigate(currentPatch({ obj: `infra:${row.name}` }))} data-severity={severity(row)}><span>{healthLabel[row.health]}</span><strong>{row.title ?? row.name}</strong><small>{row.impacted_capabilities.length} 个能力受影响</small></button>)}</section> : null}<div className="oc-m8-table-scroll"><table><caption>按{axisRows.find(([id]) => id === axis)?.[1]}查看基础设施</caption><thead><tr><th scope="col">对象</th><th scope="col">当前分组</th><th scope="col">存在</th><th scope="col">健康</th><th scope="col">断言</th><th scope="col">波及</th></tr></thead><tbody>{filtered.slice(0, limit).map((row) => <tr key={row.name} data-selected={row.name === selectedId || undefined}><th scope="row"><button type="button" onClick={() => onNavigate(currentPatch({ obj: `infra:${row.name}` }))}>{row.title ?? row.name}<small>{row.name}</small></button></th><td>{groupFor(row, axis)}</td><td>{row.presence ? "在手" : "缺失"}</td><td data-health={row.health}>{healthLabel[row.health]}</td><td>{row.expectations.length}</td><td>{row.impacted_capabilities.length}</td></tr>)}</tbody></table></div>{limit < filtered.length ? <button type="button" className="oc-m8-load-more" onClick={() => setLimit((value) => value + 250)}>继续载入 250 个 · {limit}/{filtered.length}</button> : null}<div className="oc-m8-infra-inspector">{objectPage.isError ? <aside className="oc-m8-node-detail" role="alert"><h2>对象深链不可达</h2><p>列表事实仍保留。</p></aside> : <InfraDetail row={selected} />}</div></div>}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "Authority", value: "Operations catalog" }, { label: "Axis", value: axis }, { label: "Window", value: `${Math.min(limit, filtered.length)} / ${filtered.length}` }]} />} />;
}
