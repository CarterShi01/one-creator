import type { ReactNode } from "react";
import { AlarmClock, CircleSlash } from "lucide-react";
import type { CronJobProjection } from "../types";
import { EmptyState } from "./States";

/**
 * 定时任务(只读)—— 回答「**系统在我不看的时候自己在干什么**」。
 *
 * 落在基础设施频道而**不是**新开一个 tab:cron 是产能存量的一部分
 * (系统自动在跑的东西)，与 Machine/Hand/Component 同域。webui 把它做成独立
 * "Scheduled jobs" tab 是**工具视角**;Cockpit 按生命周期组织，它属于基建。
 *
 * 这里**没有任何写动作**,是刻意的:改 cron = 改「定时、无人在环地喂给 agent 的指令」,
 * 按 ADR 0082 §4 属私域不可控面。要改去 tailnet 内的 Hermes。
 * 同理正文(prompt/script)不在契约里 —— Brain 的构造式白名单只出存在性。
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
 * 定时任务面(只读)。
 *
 * ★ 标题与 `aria-label` **都在本组件内**，调用方不要再包一层同名 section ——
 * 否则会出现两个同名地标嵌套，屏阅读者会报两遍「定时任务」。
 * 组件自己拥有完整语义，放在哪里都自描述。
 */
function CronSection({ children }: { children: ReactNode }) {
  return (
    <section className="grid gap-2" aria-label="定时任务">
      <h3 className="m-0 text-[12px] font-semibold" style={{ color: "var(--ink-dim)" }}>
        定时任务
      </h3>
      {children}
    </section>
  );
}

export function CronPanel({ jobs }: { jobs: CronJobProjection[] | null }) {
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
            <th scope="col">任务</th>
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
                <span className="oc-cron-name">{job.name || job.id}</span>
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
        只读投影。任务正文(prompt / script)不出私域 —— 它是无人在环的 agent 指令;
        要看正文或改任务,去 Hermes。
      </p>
    </CronSection>
  );
}
