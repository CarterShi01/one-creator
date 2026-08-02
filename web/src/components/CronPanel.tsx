import type { ReactNode } from "react";
import { AlarmClock, CircleSlash } from "lucide-react";
import type { CronJobProjection } from "../types";
import { EmptyState } from "./States";

/**
 * 定时任务列表 —— 回答「**系统在我不看的时候自己在干什么**」。
 *
 * ★ 本组件只画**快照里的那一层**(metadata:名称/节奏/状态/下次/上次)。
 * 正文(prompt / script)、运行历史与写动作全部**不在这里** —— 它们是按需的,
 * 住在 `CronJobDrawer`,点某一行才拉。正文永不进快照的理由见 `contract/cron.ts`。
 *
 * 归属变更(此前挂在「基础设施」频道):cron 现在是**一级频道**「定时」。
 * 判据是问题不同 —— 基础设施回答"我有没有 cron 这项能力",这一面回答
 * "今天这几个 job 跑成了什么样"。后者是每天要扫的产能事实,不是能力清单里的一行。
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
  // 只做显示层的短化,不改语义;拿不到就是 "—",**不猜**。
  return value.replace("T", " ").replace(/([+-]\d{2}:\d{2}|Z)$/, "").slice(0, 16);
}

/**
 * 定时任务表格。
 *
 * ★ 只出 `aria-label`,**不出可见标题** —— 页面标题由「定时」频道的 `DomainHeading` 提供。
 * 组件内再来一个 h3 会让 `getByRole("heading", { name: "定时" })` 命中两个元素,
 * 屏阅读者也会听到两遍。地标语义留在 `aria-label` 上就够了。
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
  /** 给了才可点开详情。不给 = 纯只读表格(不再有调用方这么用,但保留这个形状不亏)。 */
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

  // 停用的排在最后 —— 但**不隐藏**:「我以为它还在跑」是最贵的那类误解。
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
                {/* no_agent = 纯脚本、不喂大脑 → 属于可控那一档,值得让人一眼分出来 */}
                <span className="oc-cron-kind">{job.no_agent ? "脚本" : "大脑"}</span>
                {job.profile && <span className="oc-cron-profile">@{job.profile}</span>}
                {job.model && <span className="mono oc-cron-model">{job.model}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="oc-cron-foot">
        列表是快照投影(metadata)。点名称看**指令正文与运行历史**,并可暂停 / 恢复 / 立即运行。
        座舱手动触发的运行不投递到飞书/Telegram —— 只落输出与 last_run;定时触发的照旧投递。
      </p>
    </CronSection>
  );
}
