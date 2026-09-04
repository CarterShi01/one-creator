import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { CronActionRequest, CronJobDetail } from "@oc/contract/cron";
import type { CronJobProjection } from "@oc/contract/board";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand } from "@/ui";
import { assistantApi, automationQueries, queryKeys } from "@/query";
import { assistantHref } from "./assistant-surface";

function when(value: string | null | undefined): string { return value ? value.replace("T", " ").replace(/([+-]\d{2}:\d{2}|Z)$/, "").slice(0, 16) : "—"; }
function errorText(value: unknown): string { return value instanceof Error ? value.message : "请求没有完成"; }
function stateLabel(job: CronJobProjection): string { return !job.enabled ? "停用" : job.state === "running" ? "运行中" : job.state === "error" ? "失败" : job.state === "unknown" ? "未知" : "排期中"; }
function actionLabel(action: CronActionRequest["action"]): string { return ({ "cron.create": "创建", "cron.update": "保存修改", "cron.delete": "删除", "cron.pause": "暂停", "cron.resume": "恢复", "cron.run": "立即运行" })[action]; }

interface FormValues { readonly name: string; readonly schedule: string; readonly prompt: string; readonly deliver: string; readonly model: string; }
const blankForm: FormValues = { name: "", schedule: "", prompt: "", deliver: "local", model: "" };
function valuesOf(job: CronJobDetail): FormValues { return { name: job.name, schedule: job.schedule_display || job.schedule, prompt: job.prompt ?? "", deliver: job.deliver ?? "local", model: job.model ?? "" }; }

function AutomationForm({ edit, busy, error, onCancel, onSubmit }: { readonly edit: CronJobDetail | null; readonly busy: boolean; readonly error: string; readonly onCancel: () => void; readonly onSubmit: (request: CronActionRequest) => void }) {
  const [values, setValues] = useState<FormValues>(() => edit ? valuesOf(edit) : blankForm);
  const change = (key: keyof FormValues, value: string) => setValues((current) => ({ ...current, [key]: value }));
  const invalid = !values.schedule.trim() || (!edit?.no_agent && !values.prompt.trim());
  const submit = (event: FormEvent) => {
    event.preventDefault(); if (invalid) return;
    if (edit) onSubmit({ action: "cron.update", job_id: edit.id, updates: { name: values.name.trim(), schedule: values.schedule.trim(), prompt: values.prompt, deliver: values.deliver, model: values.model } });
    else onSubmit({ action: "cron.create", prompt: values.prompt.trim(), schedule: values.schedule.trim(), ...(values.name.trim() ? { name: values.name.trim() } : {}), ...(values.deliver ? { deliver: values.deliver } : {}), ...(values.model.trim() ? { model: values.model.trim() } : {}) });
  };
  return <form className="oc-m7-automation-form" onSubmit={submit}><header><span>{edit ? "UPDATE SCHEDULE" : "NEW SCHEDULE"}</span><h2>{edit ? "编辑自动化" : "新建自动化"}</h2><p>无人值守指令保存后直接由调度 Authority 接管。</p></header>
    {error ? <p role="alert">{error}</p> : null}<label>名称<input value={values.name} maxLength={160} onChange={(event) => change("name", event.target.value)} placeholder="每日晨报" /></label>
    <label>节奏 *<input value={values.schedule} maxLength={120} onChange={(event) => change("schedule", event.target.value)} placeholder="0 9 * * * · every 1h · @daily" /></label>
    {edit?.no_agent ? <p>脚本路径不在 Cockpit 可改范围；这里只修改排期与投递。</p> : <label>指令正文 *<textarea rows={8} value={values.prompt} maxLength={32000} onChange={(event) => change("prompt", event.target.value)} placeholder="写成不依赖当前对话的自包含指令。" /></label>}
    <div><label>投递<select value={values.deliver} onChange={(event) => change("deliver", event.target.value)}><option value="local">local · 仅存输出</option><option value="origin">origin · 回复创建者</option><option value="telegram">telegram</option><option value="discord">discord</option><option value="slack">slack</option><option value="feishu">feishu</option></select></label><label>模型覆盖<input value={values.model} maxLength={64} onChange={(event) => change("model", event.target.value)} placeholder="留空使用默认" /></label></div>
    {edit?.skills.length ? <p>Skills 创建后不可改：{edit.skills.join(", ")}</p> : null}<footer><button type="button" onClick={onCancel}>取消</button><button type="submit" disabled={invalid || busy}>{busy ? "正在提交…" : edit ? "保存修改" : "创建任务"}</button></footer></form>;
}

export function AutomationSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const page = useQuery(automationQueries.page());
  const selectedId = route.params.job ?? "";
  const detail = useQuery({ ...automationQueries.job(selectedId), enabled: Boolean(selectedId) });
  const runs = useQuery({ ...automationQueries.runs(selectedId), enabled: Boolean(selectedId) });
  const [runFile, setRunFile] = useState("");
  const output = useQuery({ ...automationQueries.output(selectedId, runFile), enabled: Boolean(selectedId && runFile) });
  const [query, setQuery] = useState("");
  const [form, setForm] = useState<"create" | "edit" | null>(null);
  const [pending, setPending] = useState<CronActionRequest | null>(null);
  const [receipt, setReceipt] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { setRunFile(""); setForm(null); setPending(null); setError(""); }, [selectedId]);
  const invalidate = async () => { await Promise.all([client.invalidateQueries({ queryKey: queryKeys.automation.page() }), client.invalidateQueries({ queryKey: queryKeys.automation.job(selectedId) }), client.invalidateQueries({ queryKey: queryKeys.automation.runs(selectedId) })]); };
  const mutation = useMutation({
    mutationFn: (request: CronActionRequest) => assistantApi.cronAction(request),
    onSuccess: async (result, request) => {
      setError(""); setPending(null); setForm(null);
      setReceipt(`${actionLabel(request.action)}已生效 · ${result.audit?.state === "recorded" ? `receipt ${result.audit.receipt_id}` : result.audit?.state === "pending" ? `审计待补 ${result.audit.receipt_id}` : "Authority 已确认"}`);
      if (request.action === "cron.delete") onNavigate(assistantHref("automation"));
      await invalidate();
      if (result.status === "running") for (const delay of [1200, 2500, 5000]) window.setTimeout(() => void invalidate(), delay);
    },
    onError: (caught) => { setPending(null); setError(errorText(caught)); },
  });
  if (page.isPending) return <section className="oc-m7-page-state" role="status"><span>AUTOMATION</span><h1>正在读取排期台账</h1></section>;
  if (page.isError) return <section className="oc-m7-page-state" role="alert"><span>SOURCE FAILURE</span><h1>自动化来源没有到达</h1><p>{errorText(page.error)}</p><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const jobs = page.data.jobs;
  const visible = jobs?.filter((job) => `${job.name} ${job.id} ${job.schedule_display ?? job.schedule}`.toLowerCase().includes(query.trim().toLowerCase())) ?? [];
  const submitForm = (request: CronActionRequest) => {
    if (request.action === "cron.create" || request.action === "cron.update") mutation.mutate(request);
  };
  const ask = (request: CronActionRequest) => setPending(request);
  return <F3IndexReader label="助理自动化" state={!page.data.source.ok ? "partial" : jobs === null ? "unavailable" : "normal"} route={{ canonicalHref: assistantHref("automation"), detailParam: "job", restorationKey: "automation-title" }}
    identity={<IdentityJudgementBand eyebrow="Assistant · Scheduled work" title="自动化" meta={<span>{jobs === null ? "来源不可达" : `${jobs.length} 个 Job`} · 正文与运行输出按需读取</span>}
      judgement={<><strong>看清系统在无人值守时做什么</strong><p>未知不是空，手动运行不冒充定时投递。</p></>} actions={<button type="button" onClick={() => { setReceipt(""); setForm("create"); }}>＋ 新建任务</button>} />}
    primary={<div className="oc-m7-automation" id="automation-title" tabIndex={-1} data-selected={Boolean(selectedId || form || receipt)}>
      <section className="oc-m7-job-index"><label><span>查找 Job</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称、ID 或节奏" /></label>
        {jobs === null ? <p role="alert">Cron Authority 暂不可达；这不是“没有任务”。</p> : !visible.length ? <p>{query ? "没有匹配的 Job。" : "Authority 确认当前没有 Job。"}</p> : visible.map((job) => <button key={job.id} type="button" aria-current={job.id === selectedId || undefined} onClick={() => onNavigate(assistantHref("automation", { key: "job", value: job.id }))}><span data-state={job.state}>{stateLabel(job)}</span><strong>{job.name || job.id}</strong><small>{job.schedule_display || job.schedule}</small><em>下次 {job.enabled ? when(job.next_run_at) : "—"}</em></button>)}
      </section>
      <article className="oc-m7-job-detail">{receipt ? <p className="oc-m7-action-receipt" role="status">{receipt}</p> : null}{!form && error ? <p className="oc-m7-action-error" role="alert">{error}</p> : null}{form ? <AutomationForm key={`${form}-${selectedId}`} edit={form === "edit" ? detail.data ?? null : null} busy={mutation.isPending} error={error} onCancel={() => { setForm(null); setError(""); }} onSubmit={submitForm} /> : !selectedId ? <div className="oc-m7-job-empty"><span>SCHEDULED WORK</span><h2>选择一个 Job</h2><p>详情才会读取 prompt/script 与最近 50 次运行。</p>{receipt ? <button type="button" onClick={() => setReceipt("")}>返回 Job 列表</button> : null}</div> : detail.isPending ? <p>正在按需读取 Job 正文…</p> : detail.isError ? <div role="alert"><p>Job 不存在、不可见或暂时读不到。</p><button type="button" onClick={() => onNavigate(assistantHref("automation"))}>清除失效定位</button></div> : <>
        <header><button type="button" onClick={() => onNavigate(assistantHref("automation"))}>← Job 列表</button><span>JOB OBJECT</span><h2>{detail.data.name || detail.data.id}</h2><code>{detail.data.id}</code><div><b>{detail.data.enabled ? "已启用" : "已停用"}</b><b>{detail.data.no_agent ? "脚本" : "大脑"}</b><b>{detail.data.schedule_display || detail.data.schedule}</b></div></header>
        <section className="oc-m7-job-controls"><button type="button" onClick={() => ask(detail.data.enabled ? { action: "cron.pause", job_id: detail.data.id } : { action: "cron.resume", job_id: detail.data.id })}>{detail.data.enabled ? "暂停" : "恢复"}</button><button type="button" onClick={() => ask({ action: "cron.run", job_id: detail.data.id })}>立即运行</button><button type="button" onClick={() => setForm("edit")}>编辑</button><button type="button" onClick={() => ask({ action: "cron.delete", job_id: detail.data.id })}>删除</button></section>
        {pending ? <section className="oc-m7-action-confirm" role="alertdialog" aria-label="确认自动化动作"><strong>确认{actionLabel(pending.action)}？</strong><p>{pending.action === "cron.run" ? "手动运行只落输出与 last_run，不投递到消息通道。" : pending.action === "cron.delete" ? "Job 会删除，但已有运行输出由 Authority 保留。" : "保存后立即影响调度。"}</p><div><button type="button" onClick={() => setPending(null)}>取消</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认{actionLabel(pending.action)}</button></div></section> : null}
        <details className="oc-m7-job-body"><summary>{detail.data.script ? "脚本" : "指令正文"}</summary><pre>{detail.data.script || detail.data.prompt || "Authority 确认正文为空。"}</pre></details>
        <dl className="oc-m7-job-facts"><div><dt>下次</dt><dd>{detail.data.enabled ? when(detail.data.next_run_at) : "—"}</dd></div><div><dt>上次</dt><dd>{when(detail.data.last_run_at)}</dd></div><div><dt>结果</dt><dd>{detail.data.last_status || "—"}</dd></div><div><dt>执行身份</dt><dd>{detail.data.profile || "默认"}</dd></div></dl>
        <section className="oc-m7-run-history"><h3>运行历史 {runs.data ? `· ${runs.data.total}` : ""}</h3>{runs.isPending ? <p>正在读取历史…</p> : runs.isError ? <p role="alert">运行历史暂不可达；这不代表从未运行。</p> : !runs.data.runs.length ? <p>Authority 确认还没有运行记录。</p> : runs.data.runs.map((run) => <div key={run.filename}><button type="button" aria-expanded={runFile === run.filename} onClick={() => setRunFile((current) => current === run.filename ? "" : run.filename)}><span>{run.filename.replace(/\.md$/, "")}</span><small>{run.usage.total_tokens != null ? `${run.usage.total_tokens} tokens` : `${run.size} B`}</small></button>{runFile === run.filename ? <pre>{output.isPending ? "正在读取输出…" : output.isError ? "输出读取失败。" : output.data.content || output.data.snippet}</pre> : null}</div>)}</section>
      </>}</article>
    </div>}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "Index", value: "metadata only" }, { label: "Bodies", value: "job/run on demand" }, { label: "Write", value: "closed cron.action contract" }]} />} />;
}
