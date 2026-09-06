import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { InformationCapability, InformationConnection, InformationConnectionGroup } from "@oc/contract/information";
import { F4HierarchyBrowser } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { informationQueries } from "@/query";

interface CatalogRow {
  readonly id: string;
  readonly label: string;
  readonly group: "capability" | InformationConnectionGroup;
  readonly provider: string;
  readonly state: "connected" | "available" | "declared" | "unavailable";
  readonly description: string;
  readonly source: string;
  readonly evidence: string;
}

const groups: readonly [CatalogRow["group"], string][] = [
  ["capability", "处理能力"],
  ["inbound", "入站连接"],
  ["agent", "Agent 工具面"],
  ["processing", "内容工具"],
  ["outbound", "出站连接"],
];

const stateLabel: Record<CatalogRow["state"], string> = {
  connected: "已连接", available: "可用", declared: "已声明", unavailable: "不可用",
};

function capabilityRow(row: InformationCapability): CatalogRow {
  return {
    id: `capability:${row.id}`, label: row.label, group: "capability",
    provider: "Information", state: row.state, description: row.description,
    source: row.source_ref, evidence: "Information capability declaration",
  };
}

function connectionRow(row: InformationConnection): CatalogRow {
  return {
    id: `connection:${row.id}`, label: row.label, group: row.group,
    provider: row.provider, state: row.state, description: row.description,
    source: row.source_ref, evidence: row.evidence,
  };
}

function goodState(state: CatalogRow["state"]): boolean {
  return state === "connected" || state === "available";
}

function capabilityHref(capability = ""): string {
  const params = new URLSearchParams({ v: "assistant", assistant: "capabilities" });
  if (capability) params.set("capability", capability);
  return `/?${params.toString()}`;
}

export function InformationConnections({ route, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
}) {
  const query = useQuery(informationQueries.connections());
  const [search, setSearch] = useState("");
  const selectedId = route.params.capability ?? "";
  const rows = useMemo(() => [
    ...(query.data?.capabilities ?? []).map(capabilityRow),
    ...(query.data?.connections ?? []).map(connectionRow),
  ], [query.data]);
  const term = search.trim().toLowerCase();
  const visible = rows.filter((row) => `${row.label} ${row.provider} ${row.description}`.toLowerCase().includes(term));
  const selected = rows.find((row) => row.id === selectedId);
  const sections = groups.map(([id, label]) => ({ id, label, rows: visible.filter((row) => row.group === id) })).filter((section) => section.rows.length);

  if (query.isPending) return <section className="oc-m6-today-state" aria-busy="true"><span>INFORMATION</span><h1>正在读取能力与连接</h1></section>;
  if (query.isError) return <section className="oc-m6-today-state" role="alert"><span>SOURCE FAILURE</span><h1>Information 连接目录不可达</h1><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;

  const processorReady = query.data.processor.runtime_state === "connected";
  return <F4HierarchyBrowser
    label="Information 能力与连接"
    state={processorReady ? "normal" : "partial"}
    route={{ canonicalHref: capabilityHref(), detailParam: "capability", selectionActive: Boolean(selected), restorationKey: "information-connections-title" }}
    identity={<IdentityBand eyebrow="Information · Capability & connection" title="能力与连接" meta={<span>Information Hermes · InfoInteractionOfficer · {rows.length} 项</span>} />}
    primary={<section className="oc-m6-information-catalog" id="information-connections-title" tabIndex={-1}>
      <header><strong>{processorReady ? "Information Hermes 已连接" : "Information Hermes 当前不可达"}</strong><p>从外部入口到 Officer 判断、内容处理和可靠送达的完整能力边界。</p></header>
      <label><span>查找连接或能力</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="例如：飞书、RSSHub、内容提取" /></label>
      {sections.map((section) => <div className="oc-m6-information-catalog__group" key={section.id}><header><strong>{section.label}</strong><span>{section.rows.length}</span></header>{section.rows.map((row) => <button type="button" key={row.id} aria-current={selected?.id === row.id || undefined} onClick={() => onNavigate(capabilityHref(row.id))}><span data-good={goodState(row.state) || undefined}>{stateLabel[row.state]}</span><strong>{row.label}</strong><small>{row.provider} · {row.description}</small></button>)}</div>)}
    </section>}
    detail={<article className="oc-m6-information-catalog__detail">{selected ? <><span>INFORMATION BINDING</span><h2>{selected.label}</h2><p className="oc-m6-information-catalog__state" data-good={goodState(selected.state) || undefined}>{stateLabel[selected.state]}</p><p>{selected.description}</p><dl><div><dt>位置</dt><dd>{groups.find(([id]) => id === selected.group)?.[1]}</dd></div><div><dt>Provider</dt><dd>{selected.provider}</dd></div><div><dt>运行依据</dt><dd>{selected.evidence}</dd></div><div><dt>声明来源</dt><dd><code>{selected.source}</code></dd></div></dl></> : <><span>INFORMATION BINDING</span><h2>选择一项查看连接依据</h2><p>这里描述 Information 一级资源拥有的处理能力及其下游连接。</p></>}<aside><strong>状态含义</strong><p>“已连接”来自 Information Hermes 实时工具面；“已声明”表示接入定义已经存在，容器健康与凭证状态在系统页观测。</p></aside></article>}
    evidence={<EvidenceFooter observedAt={query.data.observed_at} items={[{ label: "Owner", value: "Information" }, { label: "Agent", value: "Information Hermes" }, { label: "Decision", value: "InfoInteractionOfficer" }]} />}
  />;
}
