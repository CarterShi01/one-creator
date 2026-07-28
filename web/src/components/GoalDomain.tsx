import { useMemo } from "react";
import type { AreaCard, GoalCard, Severity } from "../../../contract/cockpit";
import { DomainHeading, Stat } from "./DomainBits";
import { useParam } from "../url";
import type { ResourceObjectRef } from "../resource-object";

/**
 * 目标频道(ADR 0073 第五频道 · ADR 0076 拆成两个海拔)—— **注意力的分母**。
 *
 * ## 为什么是两层而不是一层
 *
 * 0073 那版把「创业」和「2026-Q4 拿到 3 个用户」压在同一张表里,于是 `venture`
 * 背着 `horizon: 2026-Q4` —— 字面意思是"创业 2026-Q4 到期"。**到期的是那个目标,
 * 不是创业。** PARA 说得更直白:
 *
 * > as long as you view your work through the lens of areas, you'll never quite know
 * > just how much is on your plate
 *
 * 所以这里是 **领域(永不结束 · 有配额 · 有健康标准)→ 目标(有期限 · 有验收 · 可完成)**。
 *
 * ## 四条纪律,逐条落在代码里
 * 1. **只投影,不持真相。** `budget` / `status` 是**只读展示**,连编辑控件都不许有
 *    (Goodhart:指标不能被被测者修改)。要改配额 → 创始人改 `goal/core/areas.yaml`。
 * 2. **注意力压缩不破。** budget / actual_share 是**库存**,绝不进导航徽标;
 *    只有 `attention` 进(见 `attention.ts`)。
 * 3. **拿不到就是 `—`,不是 0。** `actual_share: null` = 算不出来,`0` = 确实一点没花。
 * 4. **卡片形态是 gap,不是分类。** 每张领域卡回答的是「说好的 vs 实际的差在哪」,
 *    不是「这里有几个东西」。分类再准也只是摆整齐。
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

const AREA_STATUS_LABEL: Record<AreaCard["status"], string> = {
  active: "在维护",
  paused: "暂停",
  archived: "已归档",
};

const GOAL_STATUS_LABEL: Record<GoalCard["status"], string> = {
  active: "进行中",
  done: "已达成",
  dropped: "已放弃",
};

export function GoalDomain({
  areas,
  goals,
  onOpenObject,
}: {
  areas: AreaCard[];
  goals: GoalCard[];
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  // 展开哪个领域进 URL —— "我在看创业这块"这种视图才能被收藏、被发出去。
  // `replace: false`:展开领域 = 开抽屉那一档(后退应该收回去),不是改筛选词
  // (`url.ts` 的判据:这一步值不值得占一格后退历史)。
  const [open, setOpen] = useParam("area", { replace: false });

  const live = useMemo(() => areas.filter((a) => a.status === "active"), [areas]);
  const parked = useMemo(() => areas.filter((a) => a.status !== "active"), [areas]);
  const known = useMemo(() => new Set(areas.map((a) => a.slug)), [areas]);
  // 领域闭集之外的目标 —— 不硬塞进某个域,单独列出来(它本身就是一处缺口)
  const orphans = useMemo(
    () => goals.filter((g) => !g.area || !known.has(g.area)),
    [goals, known],
  );

  const basis = areas.find((a) => a.basis)?.basis ?? null;
  const shareKnown = areas.some((a) => a.actual_share != null);
  const budgetSum = live.reduce((n, a) => n + a.budget, 0);
  const needsYou = areas.filter((a) => a.attention).length + goals.filter((g) => g.attention).length;

  if (areas.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="目标" />
        <p className="text-[13px]" style={{ color: "var(--warn)" }}>
          Area 对象投影不可用。已拒绝退回单层 Goal;请修复 Brain Area 源后再展示目标体系。
        </p>
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="目标" />

      <div className="oc-statstrip">
        <Stat label="在维护的领域" value={live.length} />
        <Stat
          label="配额合计"
          value={budgetSum}
          note={budgetSum < 95 || budgetSum > 105 ? "应 ≈100 —— 注意力配额没配平" : "≈100 ✓"}
          tone={budgetSum < 95 || budgetSum > 105}
        />
        <Stat label="活目标" value={goals.filter((g) => g.status === "active").length} />
        <Stat label="需要你" value={needsYou} tone={needsYou > 0} />
      </div>

      {/* 配额分布:一条横向堆叠条。看"我说要怎么分" vs "实际怎么分了" */}
      <div
        className="grid gap-1.5 rounded-[10px] border p-3"
        style={{ borderColor: "var(--line)", background: "var(--panel2)" }}
      >
        <div
          className="flex items-baseline justify-between text-[11px]"
          style={{ color: "var(--muted)" }}
        >
          <span>配额分布(按领域)</span>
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
        <Bar areas={live} pick={(a) => a.budget} label="声明" />
        {shareKnown && <Bar areas={live} pick={(a) => a.actual_share ?? 0} label="实际" dim />}
      </div>

      <div className="grid gap-2">
        {live.map((a) => (
          <AreaTile
            key={a.slug}
            area={a}
            goals={goals.filter((g) => g.area === a.slug)}
            open={open === a.slug}
            onToggle={() => setOpen(open === a.slug ? "" : a.slug)}
            onOpenObject={onOpenObject}
          />
        ))}
      </div>

      {orphans.length > 0 && (
        <div
          className="grid gap-2 rounded-[10px] border p-3"
          style={{ borderColor: "var(--warn)", background: "var(--panel2)" }}
        >
          <p className="m-0 text-[12px]" style={{ color: "var(--warn)" }}>
            ⚠ {orphans.length} 个目标不属于任何已知领域 —— 它们吃的是谁的配额?
          </p>
          {orphans.map((g) => (
            <GoalRow key={g.slug} goal={g} onOpen={() => onOpenObject({ kind: "goal", id: g.slug })} />
          ))}
        </div>
      )}

      {parked.length > 0 && (
        <details>
          <summary className="cursor-pointer text-[12px]" style={{ color: "var(--muted)" }}>
            还有 {parked.length} 个暂停/已归档的领域 →
          </summary>
          <div className="mt-2 grid gap-2">
            {parked.map((a) => (
              <AreaTile
                key={a.slug}
                area={a}
                goals={goals.filter((g) => g.area === a.slug)}
                open={open === a.slug}
                onToggle={() => setOpen(open === a.slug ? "" : a.slug)}
                onOpenObject={onOpenObject}
              />
            ))}
          </div>
        </details>
      )}
    </section>
  );
}

function Bar({
  areas,
  pick,
  label,
  dim,
}: {
  areas: AreaCard[];
  pick: (a: AreaCard) => number;
  label: string;
  dim?: boolean;
}) {
  const total = areas.reduce((n, a) => n + pick(a), 0) || 1;
  return (
    <div className="flex items-center gap-2">
      <span className="mono w-[28px] flex-none text-[10px]" style={{ color: "var(--muted)" }}>
        {label}
      </span>
      <div
        className="flex h-[10px] flex-1 overflow-hidden rounded-[3px]"
        style={{ background: "var(--line)" }}
      >
        {areas.map((a, i) => (
          <div
            key={a.slug}
            title={`${a.title} ${Math.round(pick(a))}`}
            style={{
              width: `${(pick(a) / total) * 100}%`,
              background: `var(--accent)`,
              opacity: dim ? 0.45 : 1 - i * 0.12,
            }}
          />
        ))}
      </div>
    </div>
  );
}

/**
 * 一张**领域卡** = 一张 gap 卡。
 *
 * 恒定尺寸(ADR 0062 第一约束):7 个域就是 7 张卡,底下的目标再长也不改变这个数。
 * 展开才看得到目标与一等对象 —— 折叠态只回答"这块健不健康"。
 */
function AreaTile({
  area,
  goals,
  open,
  onToggle,
  onOpenObject,
}: {
  area: AreaCard;
  goals: GoalCard[];
  open: boolean;
  onToggle: () => void;
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  const tone = area.attention ? SEVERITY_TONE[area.attention.severity] : null;
  // ★ null = 算不出来(显示 —),0 = 确实没花。两者必须分开渲染。
  const share = area.actual_share == null ? "—" : String(area.actual_share);
  const mismatch = area.mismatch == null ? "—" : `${area.mismatch}pt`;
  const liveGoals = goals.filter((g) => g.status === "active");

  return (
    <article
      className="grid gap-2 rounded-[10px] border p-3"
      style={{
        borderColor: tone ?? "var(--line)",
        background: "var(--panel2)",
        opacity: area.status === "active" ? 1 : 0.6,
      }}
    >
      <header className="flex flex-wrap items-baseline gap-2">
        <button
          type="button"
          onClick={onToggle}
          className="oc-icon-btn grid flex-none place-items-center"
          aria-label={`${open ? "收起" : "展开"}${area.title}`}
          aria-expanded={open}
        >
          {open ? "▾" : "▸"}
        </button>
        <button
          type="button"
          onClick={() => onOpenObject({ kind: "area", id: area.slug })}
          className="m-0 cursor-pointer border-0 bg-transparent p-0 text-left text-[14px] font-semibold"
          style={{ color: "var(--ink)" }}
        >
          {area.title}
        </button>
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
          {area.slug}
        </span>
        {area.status !== "active" && (
          <span className="text-[11px]" style={{ color: "var(--muted)" }}>
            {AREA_STATUS_LABEL[area.status]}
          </span>
        )}
      </header>

      <div
        className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]"
        style={{ color: "var(--ink-dim)" }}
      >
        {/* budget 是**只读展示** —— 这里不许出现任何输入框 / 滑块 / +- 按钮 */}
        <span className="mono">配额 {area.budget}</span>
        <span className="mono">实际 {share}</span>
        <span
          className="mono"
          style={{ color: area.level ? LEVEL_TONE[area.level] : "var(--muted)" }}
        >
          错配 {mismatch}
        </span>
        <span style={{ color: "var(--muted)" }}>
          {liveGoals.length ? `${liveGoals.length} 个活目标` : "没有活目标"}
          {" · "}
          {area.projects.length ? `${area.projects.length} 个项目` : "没有项目"}
        </span>
      </div>

      {/*
        一等对象(ADR 0076 裁决 C)—— **折叠态就要看得见**。

        opc-cockpit §7 在 2026-06 写下过一句预言:"代码里要先有这些名字,
        否则前端会退化成系统监控面板" —— 它在 2026-07 的四频道重构里应验过一次
        (机会/学习两块消失、一等对象降级成项目内部语汇、从此没在任何 UI 出现)。
        所以它们**不能藏在展开态里**:要点开才看得见的名字,等于没有名字。

        折叠态放得下是因为它们本来就短(3-6 个大写英文名词),而且恒定尺寸不破 ——
        一张卡就是一行 chip,不随底下的目标/项目数量变。
      */}
      {area.objects.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          {area.objects.map((o) => (
            <span
              key={o}
              className="mono rounded-[3px] px-1.5 py-0.5 text-[11px]"
              style={{
                border: `1px solid ${area.objects_backed ? "var(--line)" : "var(--warn)"}`,
                color: area.objects_backed ? "var(--ink-dim)" : "var(--warn)",
              }}
              title={
                area.objects_backed
                  ? `${o} —— 这个域的一等对象`
                  : `${o} —— 只有名字,没有项目在实现它`
              }
            >
              {o}
            </span>
          ))}
          {!area.objects_backed && (
            <span className="text-[11px]" style={{ color: "var(--warn)" }}>
              ⚠ 只有名字,没有底座
            </span>
          )}
        </div>
      )}

      {/* gap 一句话 —— 卡片的主语。没有缺口就不占这行 */}
      {area.attention && (
        <p className="m-0 text-[12px]" style={{ color: SEVERITY_TONE[area.attention.severity] }}>
          {area.attention.note}
        </p>
      )}

      {open && (
        <div className="grid gap-2 border-t pt-2" style={{ borderColor: "var(--line)" }}>
          {goals.length > 0 ? (
            <div className="grid gap-1.5">
              {goals.map((g) => (
                <GoalRow key={g.slug} goal={g} onOpen={() => onOpenObject({ kind: "goal", id: g.slug })} />
              ))}
            </div>
          ) : (
            <p className="m-0 text-[12px]" style={{ color: "var(--muted)" }}>
              这个域这一季没有落点 —— 领域回答"我长期负责什么",目标回答"那这一季具体拿下什么"。
            </p>
          )}

          {area.projects.length > 0 && (
            <div className="flex flex-wrap gap-x-2 gap-y-1 text-[11px]">
              {area.projects.map((slug) => (
                <button
                  type="button"
                  key={slug}
                  className="mono border-0 bg-transparent p-0"
                  onClick={() => onOpenObject({ kind: "project", id: slug })}
                  style={{ color: "var(--ink-dim)" }}
                >
                  {slug}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </article>
  );
}

/** 一个**目标** —— 领域下的一行。比领域卡轻:它没有配额,只有期限与落点。 */
function GoalRow({ goal, onOpen }: { goal: GoalCard; onOpen: () => void }) {
  const tone = goal.attention ? SEVERITY_TONE[goal.attention.severity] : null;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="grid w-full gap-1 rounded-[8px] border px-2.5 py-2 text-left"
      style={{
        borderColor: tone ?? "var(--line)",
        opacity: goal.status === "active" ? 1 : 0.6,
      }}
    >
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="text-[13px]" style={{ color: "var(--ink)" }}>
          {goal.title}
        </span>
        <span className="mono text-[11px]" style={{ color: "var(--muted)" }}>
          {goal.slug}
        </span>
        {goal.status !== "active" && (
          <span className="text-[11px]" style={{ color: "var(--muted)" }}>
            {GOAL_STATUS_LABEL[goal.status]}
          </span>
        )}
        {goal.horizon && (
          <span
            className="mono text-[11px]"
            style={{ color: goal.horizon_expired ? "var(--crit)" : "var(--muted)" }}
            title={goal.horizon_expired ? "已过期 —— 续期 / 改判据 / 归档,三选一" : undefined}
          >
            {goal.horizon}
            {goal.horizon_expired ? " ⚠" : ""}
          </span>
        )}
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          {goal.projects.length ? `${goal.projects.length} 个项目` : "⚠ 没有项目在做"}
        </span>
      </div>
      {goal.attention && (
        <p className="m-0 text-[11px]" style={{ color: SEVERITY_TONE[goal.attention.severity] }}>
          {goal.attention.note}
        </p>
      )}
    </button>
  );
}
