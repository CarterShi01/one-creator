import { useMemo } from "react";
import type { AreaCard, GoalCard, Severity } from "../../../contract/cockpit";
import { DomainHeading, Stat } from "./DomainBits";
import { useParam } from "../url";
import type { ResourceObjectRef } from "../resource-object";
import { SourceStateNotice } from "./States";

/**
 * The goal channel — the denominator of attention.
 *
 * Why two layers rather than one: an earlier version put a venture and a
 * quarterly acquisition target in the same table, so the venture itself
 * ended up carrying an expiration horizon — literally implying the venture
 * expires, when what actually expires is the goal, not the venture. As PARA
 * puts it: as long as you view your work through the lens of areas, you'll
 * never quite know just how much is on your plate. So the model here is an
 * area (never-ending, has a budget, has a health standard) containing goals
 * (deadlined, has success criteria, completable).
 *
 * Four disciplines, each landing in the code:
 *
 * Projection only, never truth: budget/status are read-only display, with
 * no editing control allowed at all — a metric must not be changeable by
 * the party being measured. Changing a budget means the founder editing the
 * areas declaration directly.
 *
 * Attention compression stays unbroken: budget/actual_share are inventory
 * and never enter a navigation badge — only the attention signal does.
 *
 * Unavailable renders as a dash, never zero: a null actual share means
 * uncomputable, while zero means genuinely nothing spent.
 *
 * The card's shape is a gap, not a category. Every area card answers "where
 * does declared differ from actual," not "how many things are here" — a
 * tidy classification is still just tidiness.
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
  areaSource,
  goalSource,
  onOpenObject,
}: {
  areas: AreaCard[];
  goals: GoalCard[];
  areaSource?: { ok: boolean; state?: string; detail?: string };
  goalSource?: { ok: boolean; state?: string; detail?: string };
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  // which area is expanded lives in the URL, so a view like "I'm looking
  // at this area" can be bookmarked and shared. Pushes a new history entry
  // rather than replacing: expanding an area is opening a drawer, which
  // back should close, not adjusting a filter term
  const [open, setOpen] = useParam("area", { replace: false });

  const live = useMemo(() => areas.filter((a) => a.status === "active"), [areas]);
  const parked = useMemo(() => areas.filter((a) => a.status !== "active"), [areas]);
  const known = useMemo(() => new Set(areas.map((a) => a.slug)), [areas]);
  // a goal outside the area closed set is not forced into one — listed
  // separately, since that mismatch is itself a gap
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
        <DomainHeading title="目标" eyebrow="Direction" description="长期领域与可完成目标，以及声明配额和实际投入之间的偏差。" level={2} />
        <SourceStateNotice source={areaSource} noun="领域" emptyHint="先创建一个长期维护的领域，再为它设置阶段目标。" />
      </section>
    );
  }

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="目标" eyebrow="Direction" description="长期领域与可完成目标，以及声明配额和实际投入之间的偏差。" level={2} />

      {goalSource && !goalSource.ok && (
        <SourceStateNotice source={goalSource} noun="阶段目标" />
      )}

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

      {/* budget distribution: a horizontal stacked bar, declared allocation
          versus actual */}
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
 * One area card is one gap card.
 *
 * Fixed size: seven areas means seven cards, no matter how long the goal
 * list under any one of them grows. Goals and first-class objects are only
 * visible when expanded — the collapsed state answers only "is this area
 * healthy."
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
  // null means uncomputable, rendered as a dash; 0 means genuinely
  // nothing spent. The two must render distinctly
  const share = area.actual_share == null ? "—" : String(area.actual_share);
  const mismatch = area.mismatch == null ? "—" : `${area.mismatch}pt`;
  const liveGoals = goals.filter((g) => g.status === "active");

  return (
    <article
      className="grid gap-2 rounded-[10px] border p-3"
      style={{
        borderColor: tone ? `color-mix(in srgb, ${tone} 42%, var(--line))` : "var(--line)",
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
        {/* budget is read-only display — no input, slider, or +/- control
            may appear here */}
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
        first-class objects must be visible while collapsed.

        A design note once warned that without these names appearing in code
        first, the frontend would degrade into a plain system-monitoring
        panel — and that came true once already, during an earlier
        refactor, when two whole areas disappeared and first-class objects
        were demoted to internal project vocabulary, never surfacing in any
        UI again. So they cannot hide behind an expanded state: a name that
        needs a click to see is no name at all.

        They fit in the collapsed state because they are inherently short
        (3-6 capitalized English nouns), and fixed size stays unbroken — one
        card is one row of chips, never growing with the goal or project
        count underneath.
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

      {/* the one-line gap statement, the card's subject — if there is no
          gap, this line is simply absent */}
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

/** One goal, a row under an area — lighter than an area card, with no
 budget, only a deadline and a landing target. */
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
