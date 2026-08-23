import { useState } from "react";
import { EmptyState } from "../States";
import type { ActivityCandidateSource } from "../../types";

/**
 * 存量入口 —— 有真实 agent 活动、却还不是 OC 项目的目录。
 *
 * 这是一次**差集**的呈现,不是一张收件箱:观测到的工作目录 减去 有锚的 减去 已经
 * 拒绝过的。所以它没有「全部已读」,也不该有 —— 每一条要么变成项目,要么被明确拒绝,
 * 两条路都会让它从差集里消失。
 *
 * 两条克制:
 *
 * 1. **默认折叠。** 它按定义永远不空(人总在没接入的目录里干活),而基建页的主问题
 *    是「我的系统还好吗」。展开一个可能有五条的清单当默认,会把主问题挤下去。
 * 2. **一次只推 max_open 条**(服务端已经截好)。队列是决策面,不是待清空的收件箱;
 *    一屏摆十条会把分诊的活推回给人。
 *
 * 「接入」不在这里落地:它要建 Project(area 必填、要人确认),那是 project 自己的
 * 写口。这里只给出那条命令 —— 观测面从不创建业务对象。
 */

function when(stamp: string | null): string {
  if (!stamp) return "";
  const at = Date.parse(stamp);
  if (Number.isNaN(at)) return "";
  const days = Math.round((Date.now() - at) / 86400000);
  if (days <= 0) return "今天还在动";
  if (days === 1) return "昨天还在动";
  if (days < 30) return `${days} 天前动过`;
  return `${Math.round(days / 30)} 个月前动过`;
}

export function ActivityCandidates({
  candidates,
  onDismiss,
}: {
  candidates: ActivityCandidateSource[] | null;
  onDismiss?: (candidate: ActivityCandidateSource) => void;
}) {
  const [open, setOpen] = useState(false);

  if (candidates == null) return null;
  if (candidates.length === 0) {
    return (
      <section className="grid gap-2">
        <span className="oc-eyebrow">存量入口</span>
        <EmptyState
          title="没有在 OC 之外闷头跑的目录"
          hint="扫到的活动目录要么已经接入,要么你已经明确说过不接"
        />
      </section>
    );
  }

  return (
    <section className="grid gap-2">
      <button
        type="button"
        className="oc-surface flex items-center gap-2.5 px-3 py-2 text-left"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="oc-eyebrow flex-none">存量入口</span>
        <span className="text-xs" style={{ color: "var(--muted)" }}>
          {candidates.length} 个目录有真实活动但还不是项目
        </span>
        <span className="ml-auto text-xs" style={{ color: "var(--muted)" }}>
          {open ? "收起" : "展开"}
        </span>
      </button>
      {open ? (
        <div className="grid gap-2">
          {candidates.map((candidate) => (
            <article
              key={`${candidate.machine}:${candidate.repo_root}`}
              className="oc-surface grid gap-1.5 px-3 py-2.5"
            >
              <div className="flex items-baseline gap-2">
                <span className="mono text-xs" style={{ color: "var(--ink)" }}>
                  {candidate.repo_root}
                </span>
                <span className="text-xs" style={{ color: "var(--muted)" }}>
                  {candidate.machine}
                </span>
              </div>
              <div className="text-xs" style={{ color: "var(--muted)" }}>
                {candidate.sessions} 次会话 · {candidate.turns} 轮 ·{" "}
                {candidate.engines.join(" / ")} · {when(candidate.last_at)}
              </div>
              {candidate.head_line ? (
                <div className="text-xs" style={{ color: "var(--muted)" }}>
                  「{candidate.head_line}」
                </div>
              ) : null}
              <div className="flex items-center gap-2 pt-1">
                <code className="mono text-xs" style={{ color: "var(--muted)" }}>
                  cd {candidate.repo_root} && oc join
                </code>
                {onDismiss ? (
                  <button
                    type="button"
                    className="oc-chip ml-auto"
                    onClick={() => onDismiss(candidate)}
                  >
                    不是项目
                  </button>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      ) : null}
    </section>
  );
}
