import type { ReactNode } from "react";
import { AlarmClock, CircleSlash } from "lucide-react";
import type { CronJobProjection } from "../types";
import { EmptyState } from "./States";
import { RefLink } from "./RefLink";
import { RouteLink } from "./RouteLink";

/**
 * The scheduled-jobs list, answering "what is the system doing on its own
 * while I'm not watching."
 *
 * This component draws only the list resource's metadata layer: facts such as
 * name, cadence, status, next/last run. The body (prompt/script), run
 * history, and write actions are all absent here — they're on-demand,
 * living in a separate detail drawer, fetched only when a row is opened.
 *
 * This used to be attached to the infrastructure channel; scheduled jobs
 * are now their own top-level channel. The criterion is a different
 * question: infrastructure answers "do I have the cron capability at
 * all," this surface answers "how did today's jobs actually run." The
 * latter is a daily production fact to scan, not one line in a capability
 * list.
 */

const STATE_LABEL: Record<CronJobProjection["state"], string> = {
  idle: "排期中",
  running: "进行中",
  disabled: "已停用",
  error: "上次失败",
  unknown: "未知",
};

function when(value: string | null): string {
  if (!value) return "—";
  // display-layer abbreviation only, never changing meaning; unavailable
  // renders as a dash, never guessed
  return value.replace("T", " ").replace(/([+-]\d{2}:\d{2}|Z)$/, "").slice(0, 16);
}

/**
 * The scheduled-jobs table.
 *
 * Carries only an aria-label, no visible heading — the page title already
 * comes from the channel's own heading component. A second heading inside
 * this component would make a heading-role query match two elements, and a
 * screen reader would announce it twice. Landmark semantics on the
 * aria-label alone are sufficient.
 */
function CronSection({ children }: { children: ReactNode }) {
  return (
    <section className="grid gap-2" aria-label="定时任务">
      {children}
    </section>
  );
}

export function CronPanel({ jobs, onSelect }: {
  jobs: CronJobProjection[] | null;
  /** Only clickable to open detail when provided. Omitted means a purely
  read-only table — no caller does this anymore, but keeping this shape
  costs nothing. */
  onSelect?: (jobId: string) => void;
}) {
  if (jobs === null) {
    return (
      <CronSection>
        <EmptyState
          icon={CircleSlash}
          tone="bad"
          title="定时任务源不可达"
          hint="这不是「没有任务」—— 是这次查不到。私域不可达时座舱不拿旧值冒充现状。"
        />
      </CronSection>
    );
  }
  if (jobs.length === 0) {
    return (
      <CronSection>
        <EmptyState
          icon={AlarmClock}
          title="没有定时任务"
          hint="权威确认为空:当前没有任何 job 在排期。"
        />
      </CronSection>
    );
  }

  // disabled jobs sort last but are never hidden — "I thought it was
  // still running" is the most expensive kind of misunderstanding
  const ordered = [...jobs].sort((a, b) => Number(a.enabled === false) - Number(b.enabled === false));

  return (
    <CronSection>
      <table className="oc-crontable">
        <thead>
          <tr>
            <th scope="col">名称</th>
            <th scope="col">节奏</th>
            <th scope="col">状态</th>
            <th scope="col">下次</th>
            <th scope="col">上次</th>
            <th scope="col">执行</th>
          </tr>
        </thead>
        <tbody>
          {ordered.map((job) => (
            <tr key={job.id} className={job.enabled ? "" : "oc-cronrow-off"}>
              <th scope="row">
                {onSelect ? (
                  <button type="button" className="oc-cron-open" onClick={() => onSelect(job.id)}
                    title="查看正文与运行历史">
                    <span className="oc-cron-name">{job.name || job.id}</span>
                  </button>
                ) : (
                  <span className="oc-cron-name">{job.name || job.id}</span>
                )}
                <span className="mono oc-cron-id">{job.id}</span>
              </th>
              <td>
                <span>{job.schedule_display || "—"}</span>
                <span className="mono oc-cron-expr">{job.schedule}</span>
              </td>
              <td>
                <span className={`oc-cron-state oc-cron-state-${job.state}`}>
                  {STATE_LABEL[job.state]}
                </span>
                {job.last_error && <span className="oc-cron-err">{job.last_error}</span>}
              </td>
              <td className="mono">{job.enabled ? when(job.next_run_at) : "—"}</td>
              <td className="mono">{when(job.last_run_at)}</td>
              <td>
                {/* no_agent means a plain script never fed to the backend —
                    a controlled tier worth distinguishing at a glance */}
                <span className="oc-cron-kind">{job.no_agent ? "脚本" : "大脑"}</span>
                {job.profile_ref ? <RefLink refItem={{ label: `@${job.profile || "执行身份"}`, href: job.profile_ref }} />
                  : job.profile && <RouteLink route={{ v: "map", kind: "team", q: job.profile }}
                    className="oc-cron-profile" title="在团队中筛选这个执行身份">@{job.profile}</RouteLink>}
                {job.project_ref && <RefLink refItem={{ label: "项目", href: job.project_ref }} />}
                {job.last_session_ref && <RefLink refItem={{ label: "上次 Session", href: job.last_session_ref }} />}
                {job.model && <span className="mono oc-cron-model">{job.model}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="oc-cron-foot">
        列表只读取调度元数据。点名称再按需读取指令正文与运行历史，并可暂停 / 恢复 / 立即运行。
        座舱手动触发的运行不投递到飞书/Telegram —— 只落输出与 last_run;定时触发的照旧投递。
      </p>
    </CronSection>
  );
}
