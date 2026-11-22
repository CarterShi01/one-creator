import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type {
  ResidentAutomationSummary,
  ResidentProvider,
  ResidentRun,
} from "@oc/contract/resident";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { automationQueries } from "@/query";
import "./schedules-surface.css";

function automationHref(detail?: { key: string; value: string }): string {
  const params = new URLSearchParams({ v: "automation", automation_view: "schedules" });
  if (detail?.value) params.set(detail.key, detail.value);
  return `/cockpit?${params.toString()}`;
}

function when(value: string | number | null | undefined): string {
  if (value == null || value === "") return "—";
  const date = typeof value === "number" ? new Date(value * 1_000) : new Date(value);
  return Number.isNaN(date.valueOf())
    ? String(value)
    : date.toLocaleString("zh-CN", { hour12: false });
}

function stamp(value: string | null | undefined): number {
  const parsed = value ? Date.parse(value) : Number.NaN;
  return Number.isFinite(parsed) ? parsed : Number.POSITIVE_INFINITY;
}

function relative(value: string | null | undefined): string {
  const distance = stamp(value) - Date.now();
  if (!Number.isFinite(distance)) return "尚未排期";
  if (distance <= 0) return "即将执行";
  const minutes = Math.ceil(distance / 60_000);
  if (minutes < 60) return `${minutes} 分钟后`;
  const hours = Math.ceil(minutes / 60);
  return hours < 24 ? `${hours} 小时后` : `${Math.ceil(hours / 24)} 天后`;
}

function stateLabel(job: ResidentAutomationSummary): string {
  if (!job.enabled || job.state === "paused") return "已暂停";
  if (job.state === "degraded") return "需检查";
  if (job.state === "unavailable") return "不可用";
  return "已启用";
}

function runStatusLabel(value: string | null): string {
  if (value === "completed" || value === "succeeded") return "已完成";
  if (value === "running") return "运行中";
  if (value === "error" || value === "failed") return "失败";
  return value || "尚未运行";
}

function deliveryLabel(value: unknown): string {
  const key = typeof value === "string" ? value : "local";
  return ({ local: "仅保留在运行记录", origin: "回复创建来源", telegram: "Telegram", discord: "Discord", slack: "Slack", feishu: "飞书" } as Record<string, string>)[key] ?? key;
}

function providerName(providers: readonly ResidentProvider[], ref: string): string {
  return providers.find((provider) => provider.ref === ref)?.display_name
    ?? ref.replace(/^resident-provider:\/\//, "");
}

function AutomationOverview({ jobs, providers, onSelect }: {
  readonly jobs: readonly ResidentAutomationSummary[];
  readonly providers: readonly ResidentProvider[];
  readonly onSelect: (ref: string) => void;
}) {
  const active = jobs.filter((job) => job.enabled);
  const failing = jobs.filter((job) => job.state === "degraded" || job.state === "unavailable" || job.last_status === "failed" || job.last_status === "error");
  const queue = [...active].sort((left, right) => stamp(left.next_run_at) - stamp(right.next_run_at));
  const horizon = Date.now() + 86_400_000;
  const rail = queue.filter((job) => stamp(job.next_run_at) <= horizon).slice(0, 8);
  const ready = providers.filter((provider) => provider.state === "ready").length;
  const reported = providers.filter((provider) => provider.control_mode === "agent-reported").length;
  return <div className="oc-m7-automation-overview">
    <section className="oc-m7-shift-status" data-ready={ready > 0}><div><span>登记定时任务的 Agent · {providers.length}</span><h2>{ready ? `${ready} 个 Agent 在线` : "没有 Agent 在线"}</h2><p>OC 只记录 Agent 上报的定义与运行；调度、执行与结果留存都在 Agent 一侧。</p></div><dl><div><dt>启用</dt><dd>{active.length}</dd></div><div><dt>上报来源</dt><dd>{reported}</dd></div><div data-alert={Boolean(failing.length)}><dt>待处理</dt><dd>{failing.length}</dd></div></dl></section>
    <section className="oc-m7-shift-rail" aria-labelledby="next-shift-title"><header><div><h3 id="next-shift-title">下一班次</h3></div><small>{rail.length ? `${rail.length} 项工作已排入轨道` : "未来 24 小时没有已启用任务"}</small></header><div className="oc-m7-rail-line"><i aria-hidden="true" /><span>现在</span><span>＋6h</span><span>＋12h</span><span>＋18h</span><span>＋24h</span>{rail.map((job) => { const pct = Math.max(1, Math.min(99, (stamp(job.next_run_at) - Date.now()) / 864_000)); return <button key={job.ref} type="button" aria-label={`${job.name}，${when(job.next_run_at)}`} style={{ left: `${pct}%` }} data-state={job.state} title={`${job.name} · ${when(job.next_run_at)}`} onClick={() => onSelect(job.ref)} />; })}</div><div className="oc-m7-rail-jobs">{rail.slice(0, 4).map((job) => <button type="button" key={job.ref} onClick={() => onSelect(job.ref)}><time>{when(job.next_run_at)}</time><span>{job.name}</span><small>{providerName(providers, job.provider_ref)} · {relative(job.next_run_at)}</small></button>)}</div></section>
    <div className="oc-m7-automation-briefs"><section><header><h3>即将执行</h3></header>{!queue.length ? <p>当前没有启用的自动化。</p> : queue.slice(0, 5).map((job) => <button type="button" key={job.ref} onClick={() => onSelect(job.ref)}><span data-state={job.state}>{stateLabel(job)}</span><strong>{job.name}</strong><small>{providerName(providers, job.provider_ref)} · {relative(job.next_run_at)}</small></button>)}</section><section><header><h3>需要人工介入</h3></header>{!failing.length ? <p>没有异常自动化需要处理。</p> : failing.slice(0, 5).map((job) => <button type="button" key={job.ref} onClick={() => onSelect(job.ref)}><strong>{job.name}</strong><small>{providerName(providers, job.provider_ref)} · 最近观测为 {stateLabel(job)}</small></button>)}</section></div>
  </div>;
}

interface SelectedOutput { readonly runRef: string; readonly outputRef: string }

const noAutomations: readonly ResidentAutomationSummary[] = [];
const noProviders: readonly ResidentProvider[] = [];

function RunHistory({ automationRef }: { readonly automationRef: string }) {
  const runs = useQuery(automationQueries.runs(automationRef));
  const [selected, setSelected] = useState<SelectedOutput | null>(null);
  const output = useQuery({
    ...automationQueries.output(selected?.runRef ?? "", selected?.outputRef ?? "primary"),
    enabled: selected !== null,
  });
  useEffect(() => setSelected(null), [automationRef]);
  const choose = (run: ResidentRun) => {
    if (!run.output_available) return;
    const next = { runRef: run.ref, outputRef: run.outputs[0]?.ref ?? "primary" };
    setSelected((current) => current?.runRef === next.runRef && current.outputRef === next.outputRef ? null : next);
  };
  return <section className="oc-m7-run-history"><header><div><h3>运行记录 {runs.data ? `· ${runs.data.total}` : ""}</h3></div><small>由所在的 Agent 报告；选一次运行查看产物</small></header>{runs.isPending ? <p>正在读取历史…</p> : (runs.isError && runs.data === undefined) ? <p role="alert">运行历史暂不可达；这不代表从未运行。</p> : !runs.data.runs.length ? <p>还没有运行记录。Agent 上报运行后会出现在这里。</p> : runs.data.runs.map((run) => <div key={run.ref}><button type="button" disabled={!run.output_available} aria-expanded={selected?.runRef === run.ref} onClick={() => choose(run)}><span>{when(run.observed_at)} · {runStatusLabel(run.state)}</span><small>{run.usage.total_tokens != null ? `${run.usage.total_tokens} tokens` : run.size != null ? `${run.size} B` : run.summary || "无用量记录"}</small></button>{selected?.runRef === run.ref ? <pre>{output.isPending ? "正在读取输出…" : (output.isError && output.data === undefined) ? "输出读取失败。" : output.data?.content || "Provider 没有返回文本输出。"}</pre> : null}</div>)}</section>;
}

/** 自动化 › 定时: schedules Agents run on their own side. OC records them and triggers nothing. */
export function SchedulesSurface({ route, navigation, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const page = useQuery(automationQueries.page());
  const selectedRef = route.params.job ?? "";
  const detail = useQuery({ ...automationQueries.job(selectedRef), enabled: Boolean(selectedRef) });
  const [query, setQuery] = useState("");
  const jobs = page.data?.automations ?? noAutomations;
  const providers = page.data?.providers ?? noProviders;
  const visible = useMemo(() => jobs.filter((job) => `${job.name} ${job.ref} ${providerName(providers, job.provider_ref)} ${job.trigger.display ?? job.trigger.expression ?? ""}`.toLowerCase().includes(query.trim().toLowerCase())), [jobs, providers, query]);
  if (page.isPending) return <section className="oc-m7-page-state" role="status"><h1>正在读取 Agent 上的定时任务</h1></section>;
  if ((page.isError && page.data === undefined)) return <section className="oc-m7-page-state" role="alert"><h1>定时任务暂时读取不到</h1><p>{page.error instanceof Error ? page.error.message : "请求没有完成"}</p><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const select = (ref: string) => onNavigate(automationHref({ key: "job", value: ref }));
  const selected = detail.data;
  return <F3IndexReader label="定时" state={page.data.partial ? "partial" : "normal"} route={{ canonicalHref: automationHref(), detailParam: "job", selectionActive: Boolean(selectedRef), restorationKey: "automation-title" }}
    identity={<IdentityBand title="定时" meta={<><span>{jobs.length} 个定时任务 · 来自 {providers.length} 个 Agent</span><small className="oc-m7-record-note">这些定时任务跑在各个 Agent 自己那边。OC 只记录，不执行也不触发。</small></>} />}
    tertiaryNavigation={navigation}
    secondary={<section className="oc-m7-job-index"><label><span>查找任务</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称、Agent 或节奏" /></label>{!visible.length ? <p>{query ? "没有匹配的定时任务。" : "还没有 Agent 登记定时任务。"}</p> : visible.map((job) => <button key={job.ref} type="button" aria-current={job.ref === selectedRef || undefined} onClick={() => select(job.ref)}><span data-state={job.state}>{stateLabel(job)}</span><strong>{job.name}</strong><small>{providerName(providers, job.provider_ref)} · {job.trigger.display ?? job.trigger.expression ?? job.trigger.type}</small><em>{job.enabled ? relative(job.next_run_at) : "已暂停"}</em></button>)}</section>}
    primary={<article className="oc-m7-job-detail" id="automation-title" tabIndex={-1}>{!selectedRef ? <AutomationOverview jobs={jobs} providers={providers} onSelect={select} /> : detail.isPending ? <p className="oc-m7-job-loading">正在读取自动化与运行记录…</p> : (detail.isError && detail.data === undefined) || !selected ? <div role="alert" className="oc-m7-job-loading"><p>自动化不存在、不可见或暂时读不到。</p><button type="button" onClick={() => onNavigate(automationHref())}>清除失效定位</button></div> : <>
      <header><button type="button" onClick={() => onNavigate(automationHref())}>← 全部定时任务</button><span>{selected.control_mode === "agent-reported" ? "Agent 自己登记" : "从 Agent 读取"}</span><h2>{selected.name}</h2><code>{selected.ref}</code><div><b>{providerName(providers, selected.provider_ref)}</b><b>{stateLabel(selected)}</b><b>{selected.trigger.display ?? selected.trigger.expression ?? selected.trigger.type}</b></div></header>
      <section className="oc-m7-job-next"><strong>{selected.enabled ? relative(selected.next_run_at) : "已在 Agent 上暂停"}</strong><time>{selected.enabled ? when(selected.next_run_at) : "由 Agent 决定何时恢复"}</time></section>
      <aside className="oc-m7-job-diagnosis"><h3>由所在的 Agent 管理</h3><p>要修改、暂停或立即运行这项自动化，请在它所在的 Agent 里操作；OC 只显示它上报的定义与运行。</p></aside>
      <dl className="oc-m7-job-facts"><div><dt>上次执行</dt><dd>{when(selected.last_run_at)}</dd></div><div><dt>最近结果</dt><dd>{runStatusLabel(selected.last_status)}</dd></div><div><dt>所在 Agent</dt><dd>{providerName(providers, selected.provider_ref)}</dd></div><div><dt>结果去向</dt><dd>{deliveryLabel(selected.output_policy.mode)}</dd></div><div><dt>新鲜度</dt><dd>{selected.freshness.state}</dd></div><div><dt>一致性</dt><dd>{selected.control_mode === "agent-reported" ? "Agent 定期上报" : "Provider 即时读取"}</dd></div></dl>
      {selected.last_error ? <aside className="oc-m7-job-diagnosis"><h3>最近一次运行出错</h3><p>{selected.last_error}</p></aside> : null}
      <details className="oc-m7-job-body" open={!selected.last_run_at}><summary>{selected.instruction_kind === "script" ? "任务脚本" : "任务意图"}</summary><pre>{selected.instruction || "Agent 没有上报任务正文。"}</pre></details>
      <RunHistory automationRef={selected.ref} />
    </>}</article>}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "来源", value: "Agent 上报" }, { label: "OC 的角色", value: "只记录" }]} />} />;
}
