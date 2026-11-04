import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type {
  ResidentAutomation,
  ResidentAutomationActionRequest,
  ResidentAutomationSummary,
  ResidentProvider,
  ResidentRun,
} from "@oc/contract/resident";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { automationQueries, queryKeys, residentApi } from "@/query";
import { assistantHref } from "./assistant-surface";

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

function errorText(value: unknown): string {
  return value instanceof Error ? value.message : "请求没有完成";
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

function actionLabel(action: ResidentAutomationActionRequest["action"]): string {
  return ({ create: "创建", update: "保存修改", delete: "删除", pause: "暂停", resume: "恢复", start: "立即运行" })[action];
}

function providerName(providers: readonly ResidentProvider[], ref: string): string {
  return providers.find((provider) => provider.ref === ref)?.display_name
    ?? ref.replace(/^resident-provider:\/\//, "");
}

function scheduleOf(job: ResidentAutomation): string {
  return job.trigger.expression ?? job.trigger.display ?? "";
}

interface FormValues {
  readonly providerRef: string;
  readonly name: string;
  readonly schedule: string;
  readonly instruction: string;
  readonly outputMode: string;
  readonly model: string;
}

const cadences = [
  ["0 9 * * *", "每天 09:00"],
  ["0 9 * * 1-5", "工作日 09:00"],
  ["30 9 * * 1", "每周一 09:30"],
  ["0 * * * *", "每小时"],
] as const;

function AutomationForm({ edit, providers, busy, error, onCancel, onSubmit }: {
  readonly edit: ResidentAutomation | null;
  readonly providers: readonly ResidentProvider[];
  readonly busy: boolean;
  readonly error: string;
  readonly onCancel: () => void;
  readonly onSubmit: (request: ResidentAutomationActionRequest) => void;
}) {
  const manageable = providers.filter((provider) => provider.control_mode === "api-managed"
    && provider.supported_actions.includes("manage-automations"));
  const initialSchedule = edit ? scheduleOf(edit) : "0 9 * * *";
  const [values, setValues] = useState<FormValues>(() => ({
    providerRef: edit?.provider_ref ?? manageable[0]?.ref ?? "",
    name: edit?.name ?? "",
    schedule: initialSchedule,
    instruction: edit?.instruction ?? "",
    outputMode: typeof edit?.output_policy.mode === "string" ? edit.output_policy.mode : "local",
    model: edit?.runtime_overrides.model ?? "",
  }));
  const [custom, setCustom] = useState(() => !cadences.some(([value]) => value === initialSchedule));
  const change = (key: keyof FormValues, value: string) => setValues((current) => ({ ...current, [key]: value }));
  const invalid = !values.providerRef || !values.name.trim() || !values.schedule.trim() || !values.instruction.trim();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (invalid) return;
    if (edit) {
      onSubmit({
        action: "update", automation_ref: edit.ref, expected_revision: edit.revision,
        name: values.name.trim(), instruction: values.instruction.trim(), schedule: values.schedule.trim(),
        output_mode: values.outputMode, ...(values.model.trim() ? { model: values.model.trim() } : {}),
      });
      return;
    }
    onSubmit({
      action: "create", provider_ref: values.providerRef, name: values.name.trim(),
      instruction: values.instruction.trim(), schedule: values.schedule.trim(),
      output_mode: values.outputMode, ...(values.model.trim() ? { model: values.model.trim() } : {}),
    });
  };
  return <form className="oc-m7-automation-form" onSubmit={submit}>
    <header><span>{edit ? "AUTOMATION SETTINGS" : "NEW RESIDENT AUTOMATION"}</span><h2>{edit ? "调整自动化" : "安排一项无人值守工作"}</h2><p>OC 保存统一定义，实际执行与连接能力由选定的常驻 Provider 提供。</p></header>
    {error ? <p role="alert">{error}</p> : null}
    {!edit ? <label>执行 Provider *<select value={values.providerRef} onChange={(event) => change("providerRef", event.target.value)} disabled={manageable.length < 2}>{manageable.map((provider) => <option key={provider.ref} value={provider.ref}>{provider.display_name}</option>)}</select>{!manageable.length ? <small>当前没有支持 OC 写入自动化的 Provider。</small> : null}</label> : null}
    <label>任务名称 *<input autoFocus value={values.name} maxLength={160} onChange={(event) => change("name", event.target.value)} placeholder="例如：每周检查 Team 能力缺口" /></label>
    <label>{edit?.instruction_kind === "script" ? "任务脚本 *" : "希望它完成什么 *"}<textarea rows={7} value={values.instruction} maxLength={32000} onChange={(event) => change("instruction", event.target.value)} placeholder="写成不依赖当前对话的自包含任务，并说明最终产物。" /></label>
    <fieldset className="oc-m7-cadence"><legend>执行节奏</legend>{cadences.map(([value, label]) => <label key={value}><input type="radio" name="cadence" checked={!custom && values.schedule === value} onChange={() => { setCustom(false); change("schedule", value); }} /><span>{label}</span></label>)}<label><input type="radio" name="cadence" checked={custom} onChange={() => setCustom(true)} /><span>自定义</span></label></fieldset>
    {custom ? <label>调度表达式 *<input value={values.schedule} maxLength={120} onChange={(event) => change("schedule", event.target.value)} placeholder="0 9 * * * · @daily" /></label> : null}
    <details className="oc-m7-automation-advanced"><summary>高级设置</summary><div><label>结果投递<select value={values.outputMode} onChange={(event) => change("outputMode", event.target.value)}><option value="local">仅保留在运行记录</option><option value="origin">回复创建来源</option><option value="telegram">Telegram</option><option value="discord">Discord</option><option value="slack">Slack</option><option value="feishu">飞书</option></select></label><label>模型覆盖<input value={values.model} maxLength={64} onChange={(event) => change("model", event.target.value)} placeholder="留空使用 Provider 默认模型" /></label>{!custom ? <label>实际排期<input readOnly value={values.schedule} /></label> : null}</div></details>
    {edit?.runtime_overrides.skills?.length ? <p>预载 Skills：{edit.runtime_overrides.skills.join(", ")}</p> : null}
    <footer><button type="button" onClick={onCancel}>取消</button><button type="submit" disabled={invalid || busy}>{busy ? "正在提交…" : edit ? "保存设置" : "创建自动化"}</button></footer>
  </form>;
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
    <section className="oc-m7-shift-status" data-ready={ready > 0}><div><span>RESIDENT PROVIDERS · {providers.length}</span><h2>{ready ? `${ready} 个执行宿主可用` : "常驻能力需要检查"}</h2><p>OC 维护统一定义和状态投影；Provider 负责调度、执行与结果留存。</p></div><dl><div><dt>启用</dt><dd>{active.length}</dd></div><div><dt>API 管理</dt><dd>{providers.length - reported}</dd></div><div data-alert={Boolean(failing.length)}><dt>待处理</dt><dd>{failing.length}</dd></div></dl></section>
    <section className="oc-m7-shift-rail" aria-labelledby="next-shift-title"><header><div><span>NEXT 24 HOURS</span><h3 id="next-shift-title">下一班次</h3></div><small>{rail.length ? `${rail.length} 项工作已排入轨道` : "未来 24 小时没有已启用任务"}</small></header><div className="oc-m7-rail-line"><i aria-hidden="true" /><span>现在</span><span>＋6h</span><span>＋12h</span><span>＋18h</span><span>＋24h</span>{rail.map((job) => { const pct = Math.max(1, Math.min(99, (stamp(job.next_run_at) - Date.now()) / 864_000)); return <button key={job.ref} type="button" aria-label={`${job.name}，${when(job.next_run_at)}`} style={{ left: `${pct}%` }} data-state={job.state} title={`${job.name} · ${when(job.next_run_at)}`} onClick={() => onSelect(job.ref)} />; })}</div><div className="oc-m7-rail-jobs">{rail.slice(0, 4).map((job) => <button type="button" key={job.ref} onClick={() => onSelect(job.ref)}><time>{when(job.next_run_at)}</time><span>{job.name}</span><small>{providerName(providers, job.provider_ref)} · {relative(job.next_run_at)}</small></button>)}</div></section>
    <div className="oc-m7-automation-briefs"><section><header><span>QUEUE</span><h3>即将执行</h3></header>{!queue.length ? <p>当前没有启用的自动化。</p> : queue.slice(0, 5).map((job) => <button type="button" key={job.ref} onClick={() => onSelect(job.ref)}><span data-state={job.state}>{stateLabel(job)}</span><strong>{job.name}</strong><small>{providerName(providers, job.provider_ref)} · {relative(job.next_run_at)}</small></button>)}</section><section><header><span>TAKEOVER</span><h3>需要人工介入</h3></header>{!failing.length ? <p>没有异常自动化需要接管。</p> : failing.slice(0, 5).map((job) => <button type="button" key={job.ref} onClick={() => onSelect(job.ref)}><strong>{job.name}</strong><small>{providerName(providers, job.provider_ref)} · 最近观测为 {stateLabel(job)}</small></button>)}</section></div>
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
  return <section className="oc-m7-run-history"><header><div><span>RUN TIMELINE</span><h3>运行记录 {runs.data ? `· ${runs.data.total}` : ""}</h3></div><small>由对应 Provider 报告；选择一次运行查看产物</small></header>{runs.isPending ? <p>正在读取历史…</p> : runs.isError ? <p role="alert">运行历史暂不可达；这不代表从未运行。</p> : !runs.data.runs.length ? <p>还没有运行记录。可在可控 Provider 上手动执行一次验证链路。</p> : runs.data.runs.map((run) => <div key={run.ref}><button type="button" disabled={!run.output_available} aria-expanded={selected?.runRef === run.ref} onClick={() => choose(run)}><span>{when(run.observed_at)} · {runStatusLabel(run.state)}</span><small>{run.usage.total_tokens != null ? `${run.usage.total_tokens} tokens` : run.size != null ? `${run.size} B` : run.summary || "无用量记录"}</small></button>{selected?.runRef === run.ref ? <pre>{output.isPending ? "正在读取输出…" : output.isError ? "输出读取失败。" : output.data?.content || "Provider 没有返回文本输出。"}</pre> : null}</div>)}</section>;
}

export function AutomationSurface({ route, navigation, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const page = useQuery(automationQueries.page());
  const selectedRef = route.params.job ?? "";
  const detail = useQuery({ ...automationQueries.job(selectedRef), enabled: Boolean(selectedRef) });
  const [query, setQuery] = useState("");
  const [form, setForm] = useState<"create" | "edit" | null>(null);
  const [pending, setPending] = useState<ResidentAutomationActionRequest | null>(null);
  const [receipt, setReceipt] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { setForm(null); setPending(null); setError(""); }, [selectedRef]);
  const invalidate = async (ref = selectedRef) => {
    await Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.automation.page() }),
      ...(ref ? [client.invalidateQueries({ queryKey: queryKeys.automation.job(ref) }), client.invalidateQueries({ queryKey: queryKeys.automation.runs(ref) })] : []),
    ]);
  };
  const mutation = useMutation({
    mutationFn: (request: ResidentAutomationActionRequest) => residentApi.automationAction(request),
    onSuccess: async (result, request) => {
      setError(""); setPending(null); setForm(null);
      setReceipt(`${actionLabel(request.action)}已生效 · ${result.audit?.state === "recorded" ? `receipt ${result.audit.receipt_id}` : result.audit?.state === "pending" ? `审计待补 ${result.audit.receipt_id}` : "Provider 已确认"}`);
      if (request.action === "delete") onNavigate(assistantHref("automation"));
      else if (request.action === "create") onNavigate(assistantHref("automation", { key: "job", value: result.automation_ref }));
      await invalidate(result.automation_ref);
      if (request.action === "start") for (const delay of [1_200, 2_500, 5_000]) window.setTimeout(() => void invalidate(result.automation_ref), delay);
    },
    onError: (caught) => { setPending(null); setError(errorText(caught)); },
  });
  const jobs = page.data?.automations ?? noAutomations;
  const providers = page.data?.providers ?? noProviders;
  const visible = useMemo(() => jobs.filter((job) => `${job.name} ${job.ref} ${providerName(providers, job.provider_ref)} ${job.trigger.display ?? job.trigger.expression ?? ""}`.toLowerCase().includes(query.trim().toLowerCase())), [jobs, providers, query]);
  if (page.isPending) return <section className="oc-m7-page-state" role="status"><span>AUTOMATION</span><h1>正在读取常驻自动化</h1></section>;
  if (page.isError) return <section className="oc-m7-page-state" role="alert"><span>SOURCE FAILURE</span><h1>自动化来源没有到达</h1><p>{errorText(page.error)}</p><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const select = (ref: string) => onNavigate(assistantHref("automation", { key: "job", value: ref }));
  const selected = detail.data;
  const controllable = selected?.control_mode === "api-managed";
  const supports = (action: string) => controllable && Boolean(selected?.supported_actions.includes(action));
  const canCreate = providers.some((provider) => provider.control_mode === "api-managed" && provider.supported_actions.includes("manage-automations"));
  return <F3IndexReader label="自动化" state={page.data.partial ? "partial" : "normal"} route={{ canonicalHref: assistantHref("automation"), detailParam: "job", selectionActive: Boolean(selectedRef || form || receipt), restorationKey: "automation-title" }} identity={<IdentityBand eyebrow="Agent · Automation" title="定时任务" meta={<span>{jobs.length} 个自动化 · {providers.length} 个 Provider</span>} actions={<button type="button" disabled={!canCreate} onClick={() => { setReceipt(""); setForm("create"); }}>＋ 安排任务</button>} />} tertiaryNavigation={navigation} secondary={<section className="oc-m7-job-index"><label><span>查找任务</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称、Provider 或节奏" /></label>{!visible.length ? <p>{query ? "没有匹配的自动化。" : "当前没有自动化。"}</p> : visible.map((job) => <button key={job.ref} type="button" aria-current={job.ref === selectedRef || undefined} onClick={() => select(job.ref)}><span data-state={job.state}>{stateLabel(job)}</span><strong>{job.name}</strong><small>{providerName(providers, job.provider_ref)} · {job.trigger.display ?? job.trigger.expression ?? job.trigger.type}</small><em>{job.enabled ? relative(job.next_run_at) : "已暂停"}</em></button>)}</section>} primary={<article className="oc-m7-job-detail" id="automation-title" tabIndex={-1}>{receipt ? <p className="oc-m7-action-receipt" role="status">{receipt}</p> : null}{!form && error ? <p className="oc-m7-action-error" role="alert">{error}</p> : null}{form ? <AutomationForm key={`${form}-${selectedRef}`} edit={form === "edit" ? selected ?? null : null} providers={providers} busy={mutation.isPending} error={error} onCancel={() => { setForm(null); setError(""); }} onSubmit={(request) => mutation.mutate(request)} /> : !selectedRef ? <AutomationOverview jobs={jobs} providers={providers} onSelect={select} /> : detail.isPending ? <p className="oc-m7-job-loading">正在读取自动化与运行记录…</p> : detail.isError || !selected ? <div role="alert" className="oc-m7-job-loading"><p>自动化不存在、不可见或暂时读不到。</p><button type="button" onClick={() => onNavigate(assistantHref("automation"))}>清除失效定位</button></div> : <><header><button type="button" onClick={() => onNavigate(assistantHref("automation"))}>← 自动化总览</button><span>{selected.control_mode === "agent-reported" ? "AGENT REPORTED" : "API MANAGED"}</span><h2>{selected.name}</h2><code>{selected.ref}</code><div><b>{providerName(providers, selected.provider_ref)}</b><b>{stateLabel(selected)}</b><b>{selected.trigger.display ?? selected.trigger.expression ?? selected.trigger.type}</b></div></header><section className="oc-m7-job-next"><span>NEXT ACTION</span><strong>{selected.enabled ? relative(selected.next_run_at) : "等待恢复排期"}</strong><time>{selected.enabled ? when(selected.next_run_at) : "当前已暂停"}</time></section>{controllable ? <section className="oc-m7-job-controls">{supports("start-run") ? <button type="button" onClick={() => setPending({ action: "start", automation_ref: selected.ref })}>立即运行</button> : null}{supports(selected.enabled ? "pause" : "resume") ? <button type="button" onClick={() => setPending(selected.enabled ? { action: "pause", automation_ref: selected.ref, expected_revision: selected.revision } : { action: "resume", automation_ref: selected.ref, expected_revision: selected.revision })}>{selected.enabled ? "暂停排期" : "恢复排期"}</button> : null}{supports("update") ? <button type="button" onClick={() => setForm("edit")}>设置</button> : null}{supports("delete") ? <button type="button" onClick={() => setPending({ action: "delete", automation_ref: selected.ref, expected_revision: selected.revision })}>删除</button> : null}</section> : <aside className="oc-m7-job-diagnosis"><span>OBSERVATION ONLY</span><h3>由宿主 Agent 管理</h3><p>OC 读取它上报的定义、运行与新鲜度，不向该宿主假设不存在的控制 API。</p></aside>}{pending ? <section className="oc-m7-action-confirm" role="alertdialog" aria-label="确认自动化动作"><strong>确认{actionLabel(pending.action)}？</strong><p>{pending.action === "start" ? "会要求对应 Provider 立即开始一次执行。" : pending.action === "delete" ? "定义会从对应 Provider 删除；已有运行结果遵循宿主保留策略。" : "保存后会立即影响对应 Provider 的调度。"}</p><div><button type="button" onClick={() => setPending(null)}>取消</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认{actionLabel(pending.action)}</button></div></section> : null}<dl className="oc-m7-job-facts"><div><dt>上次执行</dt><dd>{when(selected.last_run_at)}</dd></div><div><dt>最近结果</dt><dd>{runStatusLabel(selected.last_status)}</dd></div><div><dt>执行宿主</dt><dd>{providerName(providers, selected.provider_ref)}</dd></div><div><dt>结果去向</dt><dd>{deliveryLabel(selected.output_policy.mode)}</dd></div><div><dt>新鲜度</dt><dd>{selected.freshness.state}</dd></div><div><dt>一致性</dt><dd>{selected.control_mode === "agent-reported" ? "宿主定期上报" : "API 即时读取"}</dd></div></dl>{selected.last_error ? <aside className="oc-m7-job-diagnosis"><span>DIAGNOSIS</span><h3>最近一次运行需要接管</h3><p>{selected.last_error}</p>{supports("start-run") ? <button type="button" onClick={() => setPending({ action: "start", automation_ref: selected.ref })}>修复后重新运行</button> : null}</aside> : null}<details className="oc-m7-job-body" open={!selected.last_run_at}><summary>{selected.instruction_kind === "script" ? "任务脚本" : "任务意图"}</summary><pre>{selected.instruction || "Provider 没有上报任务正文。"}</pre></details><RunHistory automationRef={selected.ref} /></>}</article>} evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "Authority", value: "Resident" }, { label: "Consistency", value: "provider-qualified" }, { label: "Write", value: "supported actions only" }]} />} />;
}
