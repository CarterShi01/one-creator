import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ResidentConnection, ResidentConnectionsPage, ResidentProvider } from "@oc/contract/resident";
import { F4HierarchyBrowser } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { informationQueries } from "@/query";

/** Provider-neutral projection of externally reported Information connections. */

type CatalogGroup = "capability" | "inbound" | "application" | "outbound";
type CatalogState = ResidentConnection["state"] | ResidentProvider["state"];

interface CatalogRow {
  readonly id: string; readonly label: string; readonly group: CatalogGroup;
  readonly provider: string; readonly state: CatalogState; readonly description: string;
  readonly source: string; readonly evidence: string; readonly freshness: string;
}

const groups: readonly [CatalogGroup, string][] = [
  ["capability", "Provider 能力"], ["inbound", "入站连接"],
  ["application", "应用与工具连接"], ["outbound", "出站连接"],
];
const stateLabel: Record<CatalogState, string> = {
  declared: "已声明", probing: "检查中", ready: "可用", connected: "已连接",
  degraded: "部分可用", unavailable: "不可用", stale: "已过期",
  "authorization-required": "需要授权", disabled: "已停用",
};
const offerLabel: Record<string, string> = {
  "automation.schedule": "定时自动化", "automation.event": "事件触发",
  "automation.background": "后台执行", "connection.inbound": "接收入站信息",
  "connection.outbound": "发送外部信息", "connection.application": "连接外部应用",
  "computer.browser": "浏览器控制", "computer.desktop": "桌面控制",
  "software.control": "软件控制", "interaction.chat": "常驻对话",
};

function providerName(page: ResidentConnectionsPage, ref: string): string {
  return page.providers.find((provider) => provider.ref === ref)?.display_name ?? ref.replace(/^resident-provider:\/\//, "");
}
function capabilityRows(provider: ResidentProvider): CatalogRow[] {
  return provider.offers.map((offer) => ({
    id: `offer:${provider.ref}:${offer}`, label: offerLabel[offer] ?? offer, group: "capability",
    provider: provider.display_name, state: provider.state,
    description: `由 ${provider.display_name} 声明并以上次宿主观测确认。`, source: provider.ref,
    evidence: `${provider.control_mode} · ${offer}`, freshness: provider.freshness.state,
  }));
}
function connectionRow(page: ResidentConnectionsPage, row: ResidentConnection): CatalogRow {
  return {
    id: row.ref, label: row.name,
    group: row.direction === "inbound" ? "inbound" : row.direction === "outbound" ? "outbound" : "application",
    provider: providerName(page, row.provider_ref), state: row.state, description: row.description,
    source: row.ref, evidence: row.evidence || row.detail_code || row.control_mode,
    freshness: row.freshness.state,
  };
}
function goodState(state: CatalogState): boolean { return state === "connected" || state === "ready"; }
function capabilityHref(capability = ""): string {
  const params = new URLSearchParams({ v: "onboarding", system: "integrations" });
  if (capability) params.set("capability", capability);
  return `/cockpit?${params.toString()}`;
}

export function InformationConnections({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = useQuery(informationQueries.connections());
  const [search, setSearch] = useState("");
  const selectedId = route.params.capability ?? "";
  const rows = useMemo(() => query.data ? [
    ...query.data.providers.flatMap(capabilityRows),
    ...query.data.connections.map((row) => connectionRow(query.data, row)),
  ] : [], [query.data]);
  const term = search.trim().toLowerCase();
  const visible = rows.filter((row) => `${row.label} ${row.provider} ${row.description}`.toLowerCase().includes(term));
  const selected = rows.find((row) => row.id === selectedId);
  const sections = groups.map(([id, label]) => ({ id, label, rows: visible.filter((row) => row.group === id) })).filter((section) => section.rows.length);
  if (query.isPending) return <section className="oc-m6-today-state" aria-busy="true"><span>RESIDENT</span><h1>正在读取常驻能力</h1></section>;
  if (query.isError) return <section className="oc-m6-today-state" role="alert"><span>SOURCE FAILURE</span><h1>Resident 能力目录不可达</h1><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;
  const ready = query.data.providers.filter((provider) => provider.state === "ready").length;
  return <F4HierarchyBrowser label="信息集成" state={query.data.partial || ready < query.data.providers.length ? "partial" : "normal"}
    route={{ canonicalHref: capabilityHref(), detailParam: "capability", selectionActive: Boolean(selected), restorationKey: "information-connections-title" }}
    identity={<IdentityBand eyebrow="System · Resident integrations" title="信息集成" meta={<span>{query.data.providers.length} 个 Provider · {query.data.connections.length} 个连接</span>} />}
    primary={<section className="oc-m6-information-catalog" id="information-connections-title" tabIndex={-1}>
      <header><strong>{ready} 个常驻 Provider 可用</strong><p>这里展示常驻 Agent 能提供的系统能力和外部连接；业务信息仍由 Information 管理。</p></header>
      <label><span>查找连接或能力</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="例如：飞书、浏览器、定时任务" /></label>
      {sections.map((section) => <div className="oc-m6-information-catalog__group" key={section.id}><header><strong>{section.label}</strong><span>{section.rows.length}</span></header>{section.rows.map((row) => <button type="button" key={row.id} aria-current={selected?.id === row.id || undefined} onClick={() => onNavigate(capabilityHref(row.id))}><span data-good={goodState(row.state) || undefined}>{stateLabel[row.state]}</span><strong>{row.label}</strong><small>{row.provider} · {row.description}</small></button>)}</div>)}
    </section>}
    detail={<article className="oc-m6-information-catalog__detail">{selected ? <><span>RESIDENT BINDING</span><h2>{selected.label}</h2><p className="oc-m6-information-catalog__state" data-good={goodState(selected.state) || undefined}>{stateLabel[selected.state]}</p><p>{selected.description}</p><dl><div><dt>位置</dt><dd>{groups.find(([id]) => id === selected.group)?.[1]}</dd></div><div><dt>Provider</dt><dd>{selected.provider}</dd></div><div><dt>新鲜度</dt><dd>{selected.freshness}</dd></div><div><dt>运行依据</dt><dd>{selected.evidence}</dd></div><div><dt>稳定引用</dt><dd><code>{selected.source}</code></dd></div></dl></> : <><span>RESIDENT BINDING</span><h2>选择一项查看能力依据</h2><p>Provider、Offer 和 Connection 都来自统一 Resident 投影。</p></>}<aside><strong>与“接入与权限”的区别</strong><p>这里管理常驻 Agent 能力；机器、Code Agent、程序凭据、成员权限和 Team agentgateway 保持原边界。</p></aside></article>}
    evidence={<EvidenceFooter observedAt={query.data.observed_at} items={[{ label: "Authority", value: "Resident" }, { label: "Consistency", value: "freshness-qualified" }, { label: "Providers", value: String(query.data.providers.length) }]} />}
  />;
}
