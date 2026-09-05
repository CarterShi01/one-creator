import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { SourceObservation, SystemPage } from "@oc/contract/experience";
import type { StorageHealthItem } from "@oc/contract/authority-read";
import { F3IndexReader, F5DenseOperations, F10SettingsAdmission } from "@/floorplans";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { queryKeys, systemApi, systemQueries, type DeskEntry } from "@/query";
import "./system-surface.css";
import { MachineOnboarding } from "./machine-onboarding";

function systemHref(kind: "connections" | "health", parameter?: { key: string; value: string }): string {
  const params = new URLSearchParams({ v: "onboarding" });
  if (kind !== "connections") params.set("system", kind);
  if (parameter?.value) params.set(parameter.key, parameter.value);
  return `/?${params.toString()}`;
}

function filesHref(path?: string): string {
  const params = new URLSearchParams({ v: "memory", knowledge: "files" });
  if (path) params.set("desk_path", path);
  return `/?${params.toString()}`;
}

function healthHref(view: "sources" | "storage", source?: string): string {
  const params = new URLSearchParams({ v: "onboarding", system: "health" });
  if (view === "storage") params.set("health_view", view);
  if (source) params.set("source", source);
  return `/?${params.toString()}`;
}

function textError(error: unknown): string { return error instanceof Error ? error.message : "请求没有完成"; }
function time(value?: string | null): string { return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—"; }
function parentOf(path: string): string { return path.split("/").slice(0, -1).join("/"); }
function childOf(parent: string, name: string): string { return [parent, name].filter(Boolean).join("/"); }
function stateOf(source: SourceObservation): "healthy" | "empty" | "unavailable" | "failure" | "unknown" {
  if (source.ok) return source.state === "empty" ? "empty" : "healthy";
  if (source.state === "unavailable") return "unavailable";
  if (source.state === "error") return "failure";
  return "unknown";
}
function healthState(item: StorageHealthItem): "healthy" | "unavailable" | "failure" | "unknown" {
  if (!item.available) return "unavailable";
  if (item.ok === null) return "unknown";
  return item.ok ? "healthy" : "failure";
}
const stateLabels = { healthy: "正常", empty: "空", unavailable: "不可达", failure: "异常", unknown: "未知" } as const;

function SurfaceState({ pending, error, retry }: { readonly pending: boolean; readonly error?: unknown; readonly retry: () => void }) {
  return <section className="oc-m6-system-state" role={error ? "alert" : "status"}><span>{error ? "SOURCE FAILURE" : "READING AUTHORITY"}</span>
    <h1>{error ? "系统工作面没有到达" : "正在读取系统事实"}</h1><p>{error ? textError(error) : "不会用上次的结果填补当前未知。"}</p>
    {!pending && error ? <button type="button" onClick={retry}>重新读取</button> : null}</section>;
}

function ConnectionsSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const view = route.params.connection_view === "machines" ? "machines" : "connected";
  const navigation = <PageTabs label="连接工作视角" current={view} onNavigate={onNavigate} items={[
    { id: "connected", label: "已连接", href: systemHref("connections") },
    { id: "machines", label: "开发机接入", href: systemHref("connections", { key: "connection_view", value: "machines" }) },
  ]} />;
  return view === "machines" ? <MachineOnboarding onNavigate={onNavigate} navigation={navigation} /> : <HandCredentialsSurface navigation={navigation} />;
}

function HandCredentialsSurface({ navigation }: { navigation: ReactNode }) {
  const client = useQueryClient();
  const hands = useQuery(systemQueries.hands());
  const [label, setLabel] = useState("");
  const [engine, setEngine] = useState("cc");
  const [minted, setMinted] = useState<{ label: string; command: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const issue = useMutation({
    mutationFn: () => systemApi.issueHand(label.trim(), engine),
    onSuccess: async (result) => { setMinted({ label: result.label, command: result.install_command }); setCopied(false); setLabel(""); await client.invalidateQueries({ queryKey: queryKeys.system.hands() }); },
  });
  const revoke = useMutation({
    mutationFn: (name: string) => systemApi.revokeHand(name),
    onSuccess: async () => client.invalidateQueries({ queryKey: queryKeys.system.hands() }),
  });
  if (hands.isPending) return <>{navigation}<SurfaceState pending retry={() => void hands.refetch()} /></>;
  if (hands.isError) return <>{navigation}<SurfaceState pending={false} error={hands.error} retry={() => void hands.refetch()} /></>;
  const live = hands.data.hands.filter((hand) => !hand.revoked);
  const submit = (event: FormEvent) => { event.preventDefault(); if (label.trim()) issue.mutate(); };
  return <F10SettingsAdmission label="系统连接" route={{ canonicalHref: systemHref("connections"), restorationKey: "connections-title" }}
    identity={<IdentityBand eyebrow="System · Connections" title="机器连接" meta={<span>{live.length} 个有效 Hand · 历史连接记录不代表机器当前在线</span>} />}
    tertiaryNavigation={navigation}
    primary={<div className="oc-m6-connections-workspace" id="connections-title" tabIndex={-1}>
      <section className="oc-m6-admission"><header><span>ISSUE / ONE TIME</span><h2>签发接口访问钥匙</h2><p>仅用于 OC 接口准入，不会发现或接管 CLI 会话。命令只在本次响应中出现。</p></header>
        <form onSubmit={submit}><label>机器名<input value={label} onChange={(event) => setLabel(event.target.value)} pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,47}" placeholder="mac-air" required /></label>
          <label>执行引擎<select value={engine} onChange={(event) => setEngine(event.target.value)}><option value="cc">Claude Code</option><option value="codex">Codex</option><option value="other">其他</option></select></label>
          <button type="submit" disabled={!label.trim() || issue.isPending}>{issue.isPending ? "正在签发…" : "签发连接命令"}</button></form>
        {issue.isError ? <p className="oc-m6-inline-error" role="alert">{textError(issue.error)}</p> : null}
        {minted ? <div className="oc-m6-one-time" role="alert"><span>ONE-TIME SECRET · {minted.label}</span><code>{minted.command}</code><div><button type="button" onClick={() => { void getPlatformBridge().copyText(minted.command).then(() => setCopied(true)); }}>{copied ? "已复制" : "复制命令"}</button><button type="button" onClick={() => setMinted(null)}>我已保存，清除</button></div></div> : null}
      </section>
      <section className="oc-m6-hand-ledger"><header><span>ACCOUNT-SCOPED LEDGER</span><h2>我的 Hand</h2><p>“从未连接”和“很久未活跃”是不同状态。</p></header>
        {!live.length ? <p className="oc-m6-empty">还没有有效连接。签发后，在目标机器执行一次命令。</p> : <div className="oc-m6-ledger-table" role="table" aria-label="机器连接台账">
          <div role="row" className="oc-m6-ledger-head"><span role="columnheader">机器 / 引擎</span><span role="columnheader">活动</span><span role="columnheader">控制</span></div>
          {live.map((hand) => <div role="row" key={hand.label}><span role="cell"><strong>{hand.label}</strong><small>{hand.engine || "unknown"} · 签发 {time(hand.issued_at)}</small></span><span role="cell" data-never={!hand.last_seen || undefined}>{hand.last_seen ? time(hand.last_seen) : "从未连接"}</span><span role="cell"><button type="button" disabled={revoke.isPending} onClick={() => { if (window.confirm(`撤销「${hand.label}」？旧 token 不可恢复。`)) revoke.mutate(hand.label); }}>撤销</button></span></div>)}
        </div>}
        {revoke.isError ? <p className="oc-m6-inline-error" role="alert">{textError(revoke.error)}</p> : null}<p className="oc-m6-ledger-note">撤销后最多 60 秒完全失效，这是网关准入清单的刷新周期。</p>
      </section>
    </div>}
    evidence={<EvidenceFooter items={[{ label: "Authority", value: "Account / hands" }, { label: "Secret", value: "issuance response only" }, { label: "Revocation", value: "≤ 60 seconds" }]} />} />;
}

type SortKey = "name" | "size" | "mtime";
interface TrashReceipt { readonly trashId: string; readonly path: string; }

function decodeDeskFile(file: { readonly content?: string; readonly encoding?: "utf-8" | "base64" } | undefined): string {
  if (!file) return "";
  return file.encoding === "base64" ? `[binary base64]\n${file.content ?? ""}` : file.content ?? "";
}

function FilesSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const desk = useQuery(systemQueries.desk());
  const target = route.params.desk_path ?? "";
  const stat = useQuery({ ...systemQueries.deskStat(target), enabled: Boolean(target) });
  const targetEntry = stat.data?.entry;
  const directory = !target ? "" : targetEntry?.kind === "directory" ? target : parentOf(target);
  const listing = useQuery({ ...systemQueries.deskList(directory), enabled: !target || Boolean(targetEntry) });
  const body = useQuery({ ...systemQueries.deskRead(target), enabled: targetEntry?.kind === "file" });
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("name");
  const [newDir, setNewDir] = useState("");
  const [showNewDir, setShowNewDir] = useState(false);
  const [moveTarget, setMoveTarget] = useState("");
  const [trash, setTrash] = useState<TrashReceipt[]>([]);
  const [operationError, setOperationError] = useState("");
  const navigatePath = (path: string) => onNavigate(filesHref(path));
  const refresh = async () => {
    await Promise.all([client.invalidateQueries({ queryKey: queryKeys.system.desk() }), client.invalidateQueries({ queryKey: queryKeys.system.all })]);
  };
  const operation = useMutation({ mutationFn: (run: () => Promise<Record<string, unknown>>) => run(), onSuccess: refresh, onError: (error) => setOperationError(textError(error)) });
  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return [...(listing.data?.entries ?? [])].filter((entry) => !needle || String(entry.name ?? "").toLowerCase().includes(needle)).sort((a, b) => {
      const dirs = Number(b.kind === "directory") - Number(a.kind === "directory");
      if (dirs) return dirs;
      if (sort === "size") return (b.size ?? 0) - (a.size ?? 0);
      if (sort === "mtime") return (b.mtime_ns ?? 0) - (a.mtime_ns ?? 0);
      return String(a.name ?? "").localeCompare(String(b.name ?? ""));
    });
  }, [listing.data?.entries, query, sort]);
  if (desk.isPending) return <SurfaceState pending retry={() => void desk.refetch()} />;
  if (desk.isError) return <SurfaceState pending={false} error={desk.error} retry={() => void desk.refetch()} />;
  if (desk.data.desk === null) return <F3IndexReader label="知识文件" state="unavailable" route={{ canonicalHref: filesHref(), restorationKey: "files-title" }} onRetry={() => void desk.refetch()} />;
  const resolving = Boolean(target) && stat.isPending;
  const missing = Boolean(target) && !stat.isPending && !stat.isError && (!stat.data?.ok || !targetEntry);
  const failure = stat.error ?? listing.error ?? body.error;
  const crumbs = directory ? directory.split("/").map((name, index, all) => ({ name, path: all.slice(0, index + 1).join("/") })) : [];
  const selectedPath = targetEntry?.kind === "file" ? target : "";
  const upload = async (file: File) => {
    const encoded = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onerror = () => reject(reader.error); reader.onload = () => { const value = String(reader.result ?? ""); resolve(value.slice(value.indexOf(",") + 1)); }; reader.readAsDataURL(file); });
    operation.mutate(() => systemApi.writeDesk(childOf(directory, file.name), encoded, "base64"));
  };
  const remove = (entry: DeskEntry) => {
    const path = childOf(directory, String(entry.name ?? ""));
    operation.mutate(async () => { const result = await systemApi.trashDesk(path, String(entry.etag)); const trashId = typeof result.trash_id === "string" ? result.trash_id : ""; if (trashId) setTrash((prior) => [{ trashId, path }, ...prior].slice(0, 10)); if (target === path) navigatePath(directory); return result; });
  };
  return <F3IndexReader label="知识文件" route={{ canonicalHref: filesHref(), detailParam: "desk_path", selectionActive: Boolean(selectedPath), restorationKey: "files-title" }}
    toolbar={<div className="oc-m6-file-toolbar"><nav aria-label="Desk 路径"><button type="button" onClick={() => navigatePath("")}>Desk</button>{crumbs.map((crumb) => <span key={crumb.path}>/ <button type="button" onClick={() => navigatePath(crumb.path)}>{crumb.name}</button></span>)}</nav>
      <div><button type="button" onClick={() => void refresh()}>刷新</button><button type="button" onClick={() => setShowNewDir(true)}>新建目录</button><label>上传<input type="file" onChange={(event) => { const file = event.target.files?.[0]; if (file) void upload(file); }} /></label></div></div>}
    secondary={<section className="oc-m6-file-index"><header><label><span>在本目录查找</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="文件名" /></label><label><span>排序</span><select value={sort} onChange={(event) => setSort(event.target.value as SortKey)}><option value="name">名称</option><option value="mtime">时间</option><option value="size">大小</option></select></label></header>
        {showNewDir ? <form onSubmit={(event) => { event.preventDefault(); if (!newDir.trim()) return; operation.mutate(() => systemApi.mkdirDesk(childOf(directory, newDir.trim()))); setNewDir(""); setShowNewDir(false); }}><input autoFocus value={newDir} onChange={(event) => setNewDir(event.target.value)} placeholder="新目录名" aria-label="新目录名" /><button type="submit">创建</button><button type="button" onClick={() => setShowNewDir(false)}>取消</button></form> : null}
        {missing ? <p className="oc-m6-inline-error" role="alert">这个 Desk 对象不存在，或当前身份不可见。 <button type="button" onClick={() => navigatePath("")}>返回根目录</button></p> : resolving || listing.isPending ? <p className="oc-m6-empty">正在读取目录…</p> : failure ? <p className="oc-m6-inline-error" role="alert">{textError(failure)} <button type="button" onClick={() => navigatePath("")}>返回根目录</button></p> : !rows.length ? <p className="oc-m6-empty">{query ? "本目录没有匹配条目。" : "这个目录是空的。"}</p> : rows.map((entry) => { const path = childOf(directory, String(entry.name ?? "")); return <div className="oc-m6-file-row" key={entry.ref ?? path} data-active={path === selectedPath || undefined}><button type="button" onClick={() => navigatePath(path)}><span aria-hidden>{entry.kind === "directory" ? "DIR" : "DOC"}</span><strong>{entry.name}</strong><small>{entry.kind === "directory" ? "目录" : `${entry.size ?? 0} B`}</small></button><button type="button" disabled={!entry.etag || operation.isPending} onClick={() => remove(entry)} aria-label={`回收 ${entry.name ?? "条目"}`}>回收</button></div>; })}
      </section>}
    primary={<article className="oc-m6-file-reader" id="files-title" tabIndex={-1}><header><button type="button" onClick={() => navigatePath(directory)}>← 返回目录</button><span>ON-DEMAND BODY</span><h2>{targetEntry?.name ?? "文件预览"}</h2><code>{selectedPath || desk.data.desk.root_ref}</code></header>
        {selectedPath ? <><pre>{body.isPending ? "正在读取正文…" : body.isError ? textError(body.error) : decodeDeskFile(body.data?.file)}</pre><form onSubmit={(event) => { event.preventDefault(); if (targetEntry?.etag && moveTarget) { operation.mutate(async () => { const result = await systemApi.moveDesk(selectedPath, moveTarget, targetEntry.etag!); navigatePath(moveTarget); return result; }); } }}><label>移动 / 归档到<input value={moveTarget} onChange={(event) => setMoveTarget(event.target.value)} placeholder="Desk 相对路径" /></label><button type="submit" disabled={!moveTarget || !targetEntry?.etag}>移动</button></form></> : <p>选择文件按需读取；打开目录只列一层，不递归扫描正文。</p>}
        {operationError ? <p className="oc-m6-inline-error" role="alert">{operationError}</p> : null}{trash.length ? <aside><strong>本次会话可撤销</strong>{trash.map((receipt) => <div key={receipt.trashId}><code>{receipt.path}</code><button type="button" onClick={() => operation.mutate(async () => { const result = await systemApi.restoreDesk(receipt.trashId); setTrash((prior) => prior.filter((item) => item.trashId !== receipt.trashId)); return result; })}>恢复</button></div>)}</aside> : null}
      </article>}
    evidence={<EvidenceFooter observedAt={desk.data.observed_at} items={[{ label: "Root", value: desk.data.desk.root_ref }, { label: "Scope", value: "principal, not project" }, { label: "Trash", value: "session receipts only" }]} />} />;
}

function HealthSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const status = useQuery(systemQueries.status());
  if (status.isPending) return <SurfaceState pending retry={() => void status.refetch()} />;
  if (status.isError) return <SurfaceState pending={false} error={status.error} retry={() => void status.refetch()} />;
  const page: SystemPage = status.data;
  const sourceRows = Object.entries(page.sources).map(([name, source]) => ({ name, state: stateOf(source), detail: source.detail ?? "Authority source", at: source.fetched_at }));
  const storageRows = Object.entries(page.storage?.items ?? {}).map(([name, item]) => ({ name, state: healthState(item), detail: Object.entries(item.metrics).map(([key, value]) => `${key}=${String(value)}`).join(" · ") || "没有指标", target: item.target_ref }));
  const view: "sources" | "storage" = route.params.health_view === "storage" ? "storage" : "sources";
  const rows = view === "storage" ? storageRows : sourceRows;
  const selectedName = route.params.source ?? "";
  const selected = rows.find((row) => row.name === selectedName);
  const bad = rows.filter((row) => row.state === "failure" || row.state === "unavailable").length;
  const floorState = rows.some((row) => row.state !== "healthy" && row.state !== "empty") ? "partial" : "normal";
  return <F5DenseOperations label="系统健康" state={floorState} route={{ canonicalHref: healthHref(view), detailParam: "source", selectionActive: Boolean(route.params.source), restorationKey: "health-title" }}
    identity={<IdentityBand eyebrow={`System · Receipt / ${view}`} title={view === "storage" ? "存储健康" : "数据源健康"} meta={<span>{rows.length} 项观测 · {bad} 项需要注意</span>} actions={<button type="button" onClick={() => void status.refetch()}>重新读取收据</button>} />}
    tertiaryNavigation={<PageTabs label="健康工作视角" current={view} onNavigate={onNavigate} items={[{ id: "sources", label: "数据源", href: healthHref("sources") }, { id: "storage", label: "存储", href: healthHref("storage") }]} />}
    primary={<section className="oc-m6-health-index" id="health-title" tabIndex={-1}><header><span>CAPABILITY READINESS</span><h2>事实台账</h2><p>刷新只重新读取现有收据，不会运行 doctor。</p></header>{!rows.length ? <p className="oc-m6-empty">Authority 明确返回了空健康台账。</p> : rows.map((row) => <button key={row.name} type="button" data-state={row.state} aria-current={selectedName === row.name || undefined} onClick={() => onNavigate(healthHref(view, row.name))}><span>{stateLabels[row.state]}</span><strong>{row.name}</strong><small>{row.detail}</small></button>)}</section>}
    detail={<article className="oc-m6-health-detail"><span>SELECTED RECEIPT</span><h2>{selected?.name ?? `没有可展示的${view === "storage" ? "存储" : "数据源"}收据`}</h2>{selected ? <><p className="oc-m6-health-state" data-state={selected.state}>{stateLabels[selected.state]}</p><dl><div><dt>说明 / 指标</dt><dd>{selected.detail}</dd></div>{"at" in selected ? <div><dt>来源读取</dt><dd>{time(selected.at)}</dd></div> : null}{"target" in selected && selected.target ? <div><dt>Authority target</dt><dd><code>{selected.target}</code></dd></div> : null}</dl></> : <p>Authority 明确没有返回这个视角的健康收据。</p>}
        <div className="oc-m6-health-boundary"><strong>状态边界</strong><p>正常、不可达、空、未知分别呈现；未知不会被统计成健康。</p></div></article>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Storage receipt", value: page.storage?.generated_at ? time(page.storage.generated_at) : "unavailable" }, { label: "Freshness", value: page.storage?.stale ? `stale · ${page.storage.age_seconds ?? "?"}s` : "current receipt" }, { label: "Refresh", value: "read only · no doctor run" }]} />} />;
}

export function M6SystemSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "knowledge.files") return <FilesSurface route={route} onNavigate={onNavigate} />;
  if (surfaceId === "system.health") return <HealthSurface route={route} onNavigate={onNavigate} />;
  return <ConnectionsSurface route={route} onNavigate={onNavigate} />;
}
