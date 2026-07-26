import { useMemo } from "react";
import type { GoalCard, Severity } from "../../../contract/cockpit";
import { DomainHeading, Stat } from "./DomainBits";

/**
 * 目标频道(ADR 0073 第五频道)—— **注意力的分母**。
 *
 * 三条纪律,逐条落在代码里:
 * 1. **只投影,不持真相。** `budget` / `status` 在这里是**只读展示**,
 *    连编辑控件都不许有(Goodhart:指标不能被被测者修改,ADR 0073 裁决 D)。
 *    要改配额 → 创始人在私域改 `goal/core/goals.yaml`。
 * 2. **注意力压缩不破。** budget / actual_share 是**库存**,绝不进导航徽标;
 *    只有 `attention` 进(见 `attention.ts`)。
 * 3. **拿不到就是 `—`,不是 0。** `actual_share: null` 表示算不出来
 *    (私域无 per-project 成本源、或看板未按项目切),`0` 表示确实一点没花。
 */

const SEVERITY_TONE: Record<Severity, string> = {
  critical: "var(--crit)",
  high: "var(--crit)",
  info: "var(--accent)",
  ok: "var(--ok)",
};

const LEVEL_TONE: Record<string, string> = {
  high: "var(--crit)",
  warn: "var(--warn)",
  ok: "var(--ok)",
};

const STATUS_LABEL: Record<GoalCard["status"], string> = {
  active: "进行中",
  paused: "暂停",
  archived: "已归档",
};

export function GoalDomain({ goals }: { goals: GoalCard[] }) {
  const active = useMemo(() => goals.filter((g) => g.status === "active"), [goals]);
  const paused = useMemo(() => goals.filter((g) => g.status === "paused"), [goals]);
  const archived = useMemo(() => goals.filter((g) => g.status === "archived"), [goals]);

  // 基准:私域算出来的。cards-only 必须显式标出来 —— 不标的话读的人会把
  // 卡动估算当成 token 份额读,那就是把估算当测量(B5 §1.3)。
  const basis = goals.find((g) => g.basis)?.basis ?? null;
  const shareKnown = goals.some((g) => g.actual_share != null);
  const budgetSum = active.reduce((n, g) => n + g.budget, 0);
  const needsYou = goals.filter((g) => g.attention).length;

  if (goals.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="目标" />
        <p className="text-[13px]" style={{ color: "var(--muted)" }}>
          快照里没有目标层 —— 私域尚未落地 <code className="mono">goal/core/goals.yaml</code>(ADR 0073),
          或本次快照该源失败。这不是"你一个目标都没设"。
        </p>
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="目标" />

      <div className="oc-statstrip">
        <Stat label="进行中" value={active.length} />
        <Stat
          label="配额合计"
          value={budgetSum}
          note={budgetSum < 95 || budgetSum > 105 ? "应 ≈100 —— 注意力配额没配平" : "≈100 ✓"}
          tone={budgetSum < 95 || budgetSum > 105}
        />
        <Stat label="需要你" value={needsYou} tone={needsYou > 0} />
      </div>

      {/* 配额分布:一条横向堆叠条。看"我说要怎么分" vs "实际怎么分了" */}
      <div className="grid gap-1.5 rounded-[10px] border p-3" style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
        <div className="flex items-baseline justify-between text-[11px]" style={{ color: "var(--muted)" }}>
          <span>配额分布</span>
          {basis === "cards-only" ? (
            <span style={{ color: "var(--warn)" }}>
              ⚠ 基准 cards-only(无 per-project 成本源,仅按卡动估算,精度低)
            </span>
          ) : basis ? (
            <span className="mono">基准 {basis}</span>
          ) : (
            <span>实际份额未知 —— 私域未产出</span>
          )}
        </div>
        <Bar goals={active} pick={(g) => g.budget} label="声明" />
        {shareKnown && <Bar goals={active} pick={(g) => g.actual_share ?? 0} label="实际" dim />}
      </div>

      <div className="grid gap-2">
        {[...active, ...paused].map((g) => (
          <GoalTile key={g.slug} goal={g} />
        ))}
      </div>

      {archived.length > 0 && (
        <details>
          <summary className="cursor-pointer text-[12px]" style={{ color: "var(--muted)" }}>
            还有 {archived.length} 个已归档 →
          </summary>
          <div className="mt-2 grid gap-2">
            {archived.map((g) => (
              <GoalTile key={g.slug} goal={g} />
            ))}
          </div>
        </details>
      )}
    </section>
  );
}

function Bar({
  goals, pick, label, dim,
}: { goals: GoalCard[]; pick: (g: GoalCard) => number; label: string; dim?: boolean }) {
  const total = goals.reduce((n, g) => n + pick(g), 0) || 1;
  return (
    <div className="flex items-center gap-2">
      <span className="mono w-[28px] flex-none text-[10px]" style={{ color: "var(--muted)" }}>{label}</span>
      <div className="flex h-[10px] flex-1 overflow-hidden rounded-[3px]" style={{ background: "var(--line)" }}>
        {goals.map((g, i) => (
          <div
            key={g.slug}
            title={`${g.title} ${Math.round(pick(g))}`}
            style={{
              width: `${(pick(g) / total) * 100}%`,
              background: `var(--accent)`,
              opacity: dim ? 0.45 : 1 - i * 0.18,
            }}
          />
        ))}
      </div>
    </div>
  );
}

function GoalTile({ goal }: { goal: GoalCard }) {
  const tone = goal.attention ? SEVERITY_TONE[goal.attention.severity] : null;
  // ★ null = 算不出来(显示 —),0 = 确实没花。两者必须分开渲染。
  const share = goal.actual_share == null ? "—" : String(goal.actual_share);
  const mismatch = goal.mismatch == null ? "—" : `${goal.mismatch}pt`;

  return (
    <article
      className="grid gap-2 rounded-[10px] border p-3"
      style={{
        borderColor: tone ?? "var(--line)",
        background: "var(--panel2)",
        opacity: goal.status === "active" ? 1 : 0.6,
      }}
    >
      <header className="flex flex-wrap items-baseline gap-2">
        <h3 className="m-0 text-[14px] font-semibold" style={{ color: "var(--ink)" }}>{goal.title}</h3>
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>{goal.slug}</span>
        {goal.status !== "active" && (
          <span className="text-[11px]" style={{ color: "var(--muted)" }}>{STATUS_LABEL[goal.status]}</span>
        )}
        {goal.horizon && (
          <span
            className="mono text-[11px]"
            style={{ color: goal.horizon_expired ? "var(--crit)" : "var(--muted)" }}
            title={goal.horizon_expired ? "已过期 —— 续期 / 改配额 / 归档,三选一" : undefined}
          >
            {goal.horizon}{goal.horizon_expired ? " ⚠" : ""}
          </span>
        )}
      </header>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]" style={{ color: "var(--ink-dim)" }}>
        {/* budget 是**只读展示** —— 这里不许出现任何输入框 / 滑块 / +- 按钮 */}
        <span className="mono">budget {goal.budget}</span>
        <span className="mono">实际 {share}</span>
        <span className="mono" style={{ color: goal.level ? LEVEL_TONE[goal.level] : "var(--muted)" }}>
          错配 {mismatch}
        </span>
        <span style={{ color: "var(--muted)" }}>
          {goal.projects.length ? `${goal.projects.length} 个项目` : "⚠ 没有项目挂在这个目标下"}
        </span>
      </div>

      {goal.horizon_expired && (
        <p className="m-0 text-[12px]" style={{ color: "var(--crit)" }}>
          horizon 已过 —— <strong>续期 / 改配额 / 归档,三选一</strong>。到期不代表做得不好,只代表该重新决定了。
        </p>
      )}

      {goal.projects.length > 0 && (
        <div className="flex flex-wrap gap-x-2 gap-y-1 border-t pt-2 text-[11px]" style={{ borderColor: "var(--line)" }}>
          {goal.projects.map((slug) => (
            <a key={slug} className="mono" href={`?v=projects&q=${encodeURIComponent(slug)}`} style={{ color: "var(--ink-dim)" }}>
              {slug}
            </a>
          ))}
        </div>
      )}
    </article>
  );
}
