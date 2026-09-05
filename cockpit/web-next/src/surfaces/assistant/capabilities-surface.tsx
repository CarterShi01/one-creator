import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import { F4HierarchyBrowser } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { assistantQueries } from "@/query";
import { assistantHref } from "./assistant-surface";

interface CapabilityRow { readonly id: string; readonly label: string; readonly group: "Capability" | "Skill" | "MCP" | "Plugin" | "Component" | "Dependency" | "Unclassified"; readonly owner: string; readonly state: string; readonly source: string; readonly detail: string; }
function object(value: unknown): Record<string, unknown> | null { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null; }
function explicitGroup(row: Record<string, unknown>, fallback: CapabilityRow["group"]): CapabilityRow["group"] {
  const declared = String(row.kind ?? row.type ?? row.category ?? "").toLowerCase();
  if (declared === "skill") return "Skill"; if (declared === "mcp") return "MCP"; if (declared === "plugin") return "Plugin"; if (declared === "capability") return "Capability";
  return fallback;
}
function rowOf(value: unknown, index: number, fallback: "Component" | "Dependency"): CapabilityRow | null {
  const row = object(value); if (!row) return null;
  const label = String(row.title ?? row.name ?? row.id ?? row.ref ?? `${fallback} ${index + 1}`);
  return { id: String(row.ref ?? row.id ?? row.name ?? `${fallback}-${index}`), label, group: explicitGroup(row, fallback), owner: String(row.owner_ref ?? row.owner ?? "owner 未声明"), state: String(row.state ?? row.health_state ?? row.availability ?? "unknown"), source: String(row.source_ref ?? row.ref ?? "operations resident-status"), detail: String(row.description ?? row.detail ?? "服务端未提供额外说明") };
}
function featuresOf(value: Record<string, unknown> | undefined): CapabilityRow[] {
  const capabilityRoot = object(value?.capabilities) ?? {};
  const features = object(capabilityRoot.features) ?? capabilityRoot;
  return Object.entries(features).filter(([, enabled]) => typeof enabled === "boolean" || typeof enabled === "string" || Array.isArray(enabled)).map(([name, enabled]) => ({ id: `capability:${name}`, label: name.replaceAll("_", " "), group: "Capability", owner: String(value?.resident_id ?? "resident-hermes"), state: enabled === true ? "available" : enabled === false ? "unavailable" : "declared", source: "assistant/capabilities", detail: Array.isArray(enabled) ? enabled.join(", ") : String(enabled) }));
}
const groupOrder: readonly CapabilityRow["group"][] = ["Capability", "Skill", "MCP", "Plugin", "Component", "Dependency", "Unclassified"];
function goodState(state: string): boolean { return ["available", "green", "ok", "ready", "healthy", "true"].includes(state.toLowerCase()); }

export function CapabilitiesSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const capabilities = useQuery(assistantQueries.capabilities());
  const components = useQuery(assistantQueries.components());
  const [query, setQuery] = useState("");
  const selectedId = route.params.capability ?? "";
  const rows = useMemo(() => {
    const base = featuresOf(capabilities.data);
    const owned = (components.data?.owned ?? []).map((value, index) => rowOf(value, index, "Component")).filter((row): row is CapabilityRow => row !== null);
    const dependencies = (components.data?.dependencies ?? []).map((value, index) => rowOf(value, index, "Dependency")).filter((row): row is CapabilityRow => row !== null);
    return [...base, ...owned, ...dependencies];
  }, [capabilities.data, components.data]);
  const visible = rows.filter((row) => `${row.label} ${row.group} ${row.owner} ${row.state}`.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = selectedId ? rows.find((row) => row.id === selectedId) : undefined;
  const groups = groupOrder.map((group) => ({ group, rows: visible.filter((row) => row.group === group) })).filter((section) => section.rows.length);
  const partial = capabilities.isError || components.isError;
  if (capabilities.isPending && components.isPending) return <section className="oc-m7-page-state" role="status"><span>DISCOVERY</span><h1>正在读取能力声明</h1></section>;
  return <F4HierarchyBrowser label="助理能力与连接" state={partial ? "partial" : "normal"} route={{ canonicalHref: assistantHref("capabilities"), detailParam: "capability", selectionActive: Boolean(selectedId), restorationKey: "capabilities-title" }}
    identity={<IdentityBand eyebrow="Assistant · Capability discovery" title="能力与连接" meta={<span>{rows.length} 条服务端声明 · {partial ? "部分来源不可达" : "来源已绑定"}</span>} />}
    primary={<section className="oc-m7-capability-index" id="capabilities-title" tabIndex={-1}><label><span>查找声明</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称、类型、owner 或状态" /></label>
      {capabilities.isError ? <p role="alert">Assistant capability probe 暂不可达。</p> : null}{components.isError ? <p role="alert">Operations component projection 暂不可达；空白不代表没有组件。</p> : null}
      {!groups.length && !partial ? <p>Authority 确认当前没有能力声明。</p> : groups.map((section) => <div className="oc-m7-capability-group" key={section.group}><header><strong>{section.group}</strong><span>{section.rows.length}</span></header>{section.rows.map((row) => <button type="button" key={row.id} aria-current={selected?.id === row.id || undefined} onClick={() => onNavigate(assistantHref("capabilities", { key: "capability", value: row.id }))}><span data-good={goodState(row.state) || undefined}>{row.state}</span><strong>{row.label}</strong><small>{row.owner}</small></button>)}</div>)}</section>}
    detail={<article className="oc-m7-capability-detail">{selected ? <><span>AUTHORITY BINDING</span><h2>{selected.label}</h2><p className="oc-m7-capability-state" data-good={goodState(selected.state) || undefined}>{selected.state}</p><dl><div><dt>类别</dt><dd>{selected.group}</dd></div><div><dt>Owner</dt><dd>{selected.owner}</dd></div><div><dt>来源</dt><dd><code>{selected.source}</code></dd></div><div><dt>声明值 / 说明</dt><dd>{selected.detail}</dd></div></dl></> : <><span>AUTHORITY BINDING</span><h2>没有选中声明</h2></>}
        <aside><strong>管理边界</strong><p>本页不创造安装、授权或配置动作。需要管理时进入对应 owner 的产品面；当前只提供发现与来源证据。</p></aside></article>}
    evidence={<EvidenceFooter items={[{ label: "Resident", value: String(capabilities.data?.resident_id ?? components.data?.resident_id ?? "resident-hermes") }, { label: "Sources", value: "capabilities + resident-status" }, { label: "Classification", value: "explicit declarations only" }]} />} />;
}
