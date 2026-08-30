import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlarmClock, CircleSlash2, FileText, LoaderCircle, Pause, Pencil, Play, Trash2, X,
} from "lucide-react";
import type { CronActionRequest, CronJobDetail, CronRunSummary } from "../../../contract/cron";
import { ApiError, applyCronAction, fetchCronJob, fetchCronRunOutput, fetchCronRuns } from "../api";
import { RefLink } from "./RefLink";
import { RouteLink } from "./RouteLink";

/**
 * On-demand detail for a scheduled job: body, run history, and four write
 * actions.
 *
 * The body (prompt/script) is never in the page, fetched only on
 * mount, the same shape used for a board card's own drawer.
 */

function when(value: string | null): string {
  if (!value) return "—";
  return value.replace("T", " ").replace(/([+-]\d{2}:\d{2}|Z)$/, "").slice(0, 16);
}

function sizeText(bytes: number): string {
  return bytes >= 1024 ? `${(bytes / 1024).toFixed(1)}KB` : `${bytes}B`;
}

/** The run time is inferred from the filename's own timestamp, falling
 back to the file's modified time when it can't be parsed. */
function runLabel(run: CronRunSummary): string {
  const stem = run.filename.replace(/\.md$/, "").replace("_", " ");
  if (/^\d{4}-\d{2}-\d{2}/.test(stem)) return stem;
  return run.modified ? new Date(run.modified * 1000).toLocaleString("zh-CN") : stem;
}

function usageStrip(run: CronRunSummary): string {
  const u = run.usage;
  const parts: string[] = [];
  // shows only fields that genuinely parsed. Missing means omitted,
  // never a zero — a real zero cost and no cost recorded are different things
  if (u.input_tokens != null) parts.push(`${Math.round(u.input_tokens / 1000)}k in`);
  if (u.output_tokens != null) parts.push(`${Math.round(u.output_tokens / 1000)}k out`);
  if (u.estimated_cost_usd != null) parts.push(`$${u.estimated_cost_usd.toFixed(4)}`);
  if (u.duration_seconds != null) parts.push(`${u.duration_seconds.toFixed(1)}s`);
  if (u.model) parts.push(u.model);
  return parts.join(" · ");
}

export function CronJobDrawer({ jobId, canWrite, onClose, onChanged, onEdit }: {
  jobId: string;
  canWrite: boolean;
  onClose: () => void;
  onChanged: () => void;
  onEdit: (detail: CronJobDetail) => void;
}) {
  const [detail, setDetail] = useState<CronJobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runs, setRuns] = useState<CronRunSummary[] | null>(null);
  const [runTotal, setRunTotal] = useState(0);
  const [openRun, setOpenRun] = useState<string | null>(null);
  const [runBody, setRunBody] = useState<string>("");
  const [runLoading, setRunLoading] = useState(false);
  const [promptOpen, setPromptOpen] = useState(false);
  const [pending, setPending] = useState<CronActionRequest | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [noticeTone, setNoticeTone] = useState<"ok" | "warn">("ok");
  const pollRef = useRef<number | null>(null);

  const load = useCallback(() => {
    let current = true;
    setLoading(true);
    setError(null);
    void fetchCronJob(jobId)
      .then((value) => { if (current) setDetail(value); })
      .catch((caught) => { if (current) setError(caught instanceof Error ? caught.message : String(caught)); })
      .finally(() => { if (current) setLoading(false); });
    void fetchCronRuns(jobId).then((page) => {
      if (!current) return;
      setRuns(page.runs);
      setRunTotal(page.total);
    }).catch(() => { if (current) setRuns(null); });
    return () => { current = false; };
  }, [jobId]);

  useEffect(() => load(), [load]);

  // "run now" is fire-and-forget: starts, then polls, and refreshes
  // history once it finishes
  useEffect(() => () => {
    if (pollRef.current != null) window.clearInterval(pollRef.current);
  }, []);

  const toggleRun = (filename: string): void => {
    if (openRun === filename) { setOpenRun(null); return; }
    setOpenRun(filename);
    setRunBody("");
    setRunLoading(true);
    void fetchCronRunOutput(jobId, filename)
      .then((value) => setRunBody(value.content || value.snippet))
      .catch((caught) => setRunBody(`读取失败:${caught instanceof Error ? caught.message : String(caught)}`))
      .finally(() => setRunLoading(false));
  };

  const submit = async (request: CronActionRequest): Promise<void> => {
    setSubmitting(true);
    setNotice(null);
    try {
      const result = await applyCronAction(request);
      setPending(null);
      if (request.action === "cron.delete") {
        onChanged();
        onClose();
        return;
      }
      if (result.status === "running") {
        setNoticeTone("ok");
        // this must be stated plainly: a run triggered from the cockpit is
        // never delivered anywhere, it only writes output and last_run
        setNotice("已触发。座舱手动运行不会投递到飞书/Telegram —— 结果看下面的运行历史。");
      } else {
        setNoticeTone("ok");
        setNotice("已生效。");
      }
      onChanged();
      load();
    } catch (caught) {
      setNoticeTone("warn");
      setNotice(caught instanceof ApiError ? `${caught.message}:${String(caught.detail ?? "")}` : String(caught));
      setPending(null);
    } finally {
      setSubmitting(false);
    }
  };

  const paused = detail ? detail.enabled === false : false;

  return (
    <div className="oc-boarddrawer-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="oc-boarddrawer oc-histdrawer" role="dialog" aria-modal="true" aria-labelledby="cron-detail-title">
        <header className="oc-drawer-head">
          <div className="min-w-0">
            <span className="oc-eyebrow">定时任务 · {jobId}</span>
            <h2 id="cron-detail-title" className="mt-1 truncate text-[16px] font-semibold">
              {detail?.name || detail?.schedule_display || "任务详情"}
            </h2>
          </div>
          <button type="button" className="oc-icon-btn" onClick={onClose} aria-label="关闭任务详情" title="关闭">
            <X size={16} aria-hidden />
          </button>
        </header>

        <div className="oc-drawer-body">
          {loading && (
            <div className="flex items-center gap-2">
              <LoaderCircle size={14} className="animate-spin" aria-hidden />正在按需读取…
            </div>
          )}
          {error && <p className="m-0 text-xs" role="alert" style={{ color: "var(--warn)" }}>{error}</p>}
          {notice && (
            <p className="m-0 text-xs" role="status"
              style={{ color: noticeTone === "warn" ? "var(--warn)" : "var(--ok)" }}>{notice}</p>
          )}

          {detail && (
            <>
              <div className="flex flex-wrap gap-2">
                <span className="oc-tag">{paused ? "已停用" : "排期中"}</span>
                <span className="oc-tag mono">{detail.schedule_display || detail.schedule}</span>
                <span className="oc-tag">{detail.no_agent ? "脚本" : "大脑"}</span>
                {detail.deliver && <RouteLink route={{ v: "onboarding", system: "connections" }}
                  className="oc-tag" title="查看投递通道的系统连接">投递 {detail.deliver} →</RouteLink>}
                {detail.profile_ref ? <RefLink refItem={{
                  label: `@${detail.profile || "执行身份"}`, href: detail.profile_ref,
                }} /> : detail.profile && <RouteLink route={{ v: "map", kind: "team", q: detail.profile }}
                  className="oc-tag" title="在团队中筛选这个执行身份">@{detail.profile} →</RouteLink>}
                {detail.project_ref && <RefLink refItem={{ label: "所属项目", href: detail.project_ref }} />}
                {detail.last_session_ref && <RefLink refItem={{ label: "上次 Session", href: detail.last_session_ref }} />}
                {detail.model && <span className="oc-tag mono">{detail.model}</span>}
              </div>

              <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-[12px]" style={{ color: "var(--muted)" }}>
                <dt>下次运行</dt><dd className="m-0 mono">{paused ? "—" : when(detail.next_run_at)}</dd>
                <dt>上次运行</dt><dd className="m-0 mono">{when(detail.last_run_at)}</dd>
                <dt>上次结果</dt><dd className="m-0">{detail.last_status || "—"}</dd>
                {detail.skills.length > 0 && (<><dt>Skills</dt><dd className="m-0 flex flex-wrap gap-x-2">
                  {detail.skills.map((skill) => <RouteLink key={skill}
                    route={{ v: "map", kind: "team", q: skill }}
                    title="在团队资源中筛选这项 Skill">{skill} →</RouteLink>)}
                </dd></>)}
              </dl>
              {detail.last_error && (
                <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>{detail.last_error}</p>
              )}

              {/* the body — collapsed since it can be long, and this screen's
                  first job is answering what cadence it runs on. */}
              {(detail.prompt || detail.script) && (
                <section className="grid gap-1.5">
                  <button type="button" className="oc-btn justify-self-start"
                    aria-expanded={promptOpen} onClick={() => setPromptOpen(!promptOpen)}>
                    <FileText size={13} aria-hidden />{detail.script ? "脚本" : "指令正文"}
                  </button>
                  {promptOpen && (
                    <pre className="oc-cron-body mono">{detail.script || detail.prompt}</pre>
                  )}
                </section>
              )}

              {canWrite && (
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="oc-btn" disabled={submitting}
                    onClick={() => setPending(paused
                      ? { action: "cron.resume", job_id: jobId }
                      : { action: "cron.pause", job_id: jobId })}>
                    {paused ? <Play size={13} aria-hidden /> : <Pause size={13} aria-hidden />}
                    {paused ? "恢复" : "暂停"}
                  </button>
                  <button type="button" className="oc-btn" disabled={submitting}
                    onClick={() => setPending({ action: "cron.run", job_id: jobId })}>
                    <AlarmClock size={13} aria-hidden />立即运行
                  </button>
                  <button type="button" className="oc-btn" onClick={() => onEdit(detail)}>
                    <Pencil size={13} aria-hidden />编辑
                  </button>
                  <button type="button" className="oc-btn" disabled={submitting}
                    onClick={() => setPending({ action: "cron.delete", job_id: jobId })}>
                    <Trash2 size={13} aria-hidden />删除
                  </button>
                </div>
              )}

              <section className="grid gap-2" aria-label="运行历史">
                <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>
                  运行历史{runs ? ` (${runTotal}${runTotal > runs.length ? `,显示最近 ${runs.length}` : ""})` : ""}
                </h3>
                {runs == null ? (
                  <p className="m-0 text-xs" style={{ color: "var(--warn)" }}>
                    运行历史读不到 —— 这不是「没跑过」,是这次查不到。
                  </p>
                ) : runs.length === 0 ? (
                  <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>还没有运行记录。</p>
                ) : runs.map((run) => (
                  <article key={run.filename} className="grid gap-1">
                    <button type="button" className="oc-cron-runrow" aria-expanded={openRun === run.filename}
                      onClick={() => toggleRun(run.filename)}>
                      <span className="mono">{runLabel(run)}</span>
                      <span className="text-[11px]" style={{ color: "var(--muted)" }}>
                        {usageStrip(run) || sizeText(run.size)}
                      </span>
                    </button>
                    {openRun === run.filename && (
                      runLoading
                        ? <div className="flex items-center gap-2 text-xs">
                            <LoaderCircle size={12} className="animate-spin" aria-hidden />读取输出…
                          </div>
                        : <pre className="oc-cron-body mono">{runBody}</pre>
                    )}
                  </article>
                ))}
              </section>
            </>
          )}
        </div>

        {/* a two-step confirm: preview then confirm, the same shape as the
            board drawer — a write action never happens from a single click. */}
        {pending && (
          <footer className="oc-boarddrawer-preview" role="region" aria-label="动作预览">
            <span className="text-xs">
              {pending.action === "cron.delete" && "删除这个定时任务?过往运行输出会保留在磁盘上。"}
              {pending.action === "cron.pause" && "暂停后它不再按排期触发。"}
              {pending.action === "cron.resume" && "恢复后调度器会重算下次运行时刻。"}
              {pending.action === "cron.run" && "立即跑一次(不投递,只落输出与 last_run)。"}
            </span>
            <span className="flex gap-2">
              <button type="button" className="oc-btn" onClick={() => setPending(null)} disabled={submitting}>
                <CircleSlash2 size={13} aria-hidden />取消
              </button>
              <button type="button" className="oc-btn action-primary" disabled={submitting}
                onClick={() => void submit(pending)}>
                {submitting ? <LoaderCircle size={13} className="animate-spin" aria-hidden /> : null}确认
              </button>
            </span>
          </footer>
        )}
      </aside>
    </div>
  );
}
