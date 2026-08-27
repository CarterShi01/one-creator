import { AlertCircle, ArrowRight, CheckCircle2, CircleDot, Radio } from "lucide-react";
import type { CockpitOverview } from "../../../contract/experience";
import type { WorkItemProjection } from "../../../contract/work-item";
import { sourceLabel, sourceStateLabel } from "../source-labels";

export function TodayOverview({ snapshot, onOpenWorkItem, onOpenSystem }: {
  snapshot: CockpitOverview;
  onOpenWorkItem: (item: WorkItemProjection) => void;
  onOpenSystem?: () => void;
}) {
  const workitemsKnown = snapshot.workitems !== null;
  const workitems = snapshot.workitems ?? [];
  const waiting = workitems.filter((item) => item.business_status === "active" && (
    item.execution_state === "awaiting-acceptance"
    || item.execution_state === "blocked"
    || (item.ledger ?? []).some((entry) => (entry.verdict === "broken" || entry.verdict === "new") && !entry.acked)
  ));
  const moving = workitems.filter((item) => item.business_status === "active"
    && ["running", "ready"].includes(item.execution_state)).slice(0, 4);
  const unavailable = Object.entries(snapshot.sources).filter(([, source]) => !source.ok);
  const completed = workitemsKnown
    ? workitems.filter((item) => item.business_status === "accepted").length
    : null;

  return (
    <section className="mb-5 grid gap-3" aria-labelledby="today-title">
      <header className="oc-page-head">
        <div>
          <h1 id="today-title" className="oc-page-title">今日</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
            先处理需要判断的事项，再查看正在推进与系统变化。
          </p>
        </div>
        <span className="oc-tag" title="当前主线">
          {!snapshot.sources.focus?.ok ? "主线源不可用" : snapshot.focus.mainline || "尚未设置主线"}
        </span>
      </header>

      <div className="grid gap-3 md:grid-cols-3">
        <OverviewCard icon={CheckCircle2} title="等待你的判断" count={workitemsKnown ? waiting.length : null}
          tone={waiting.length ? "var(--warn)" : "var(--ok)"}
          empty="没有等待验收或确认的工作" unavailable="WorkItem 数据暂不可用">
          {waiting.slice(0, 3).map((item) => (
            <WorkButton key={item.id} item={item} onOpen={() => onOpenWorkItem(item)} />
          ))}
        </OverviewCard>

        <OverviewCard icon={Radio} title="正在推进" count={workitemsKnown ? moving.length : null}
          tone="var(--accent)" empty="当前没有活跃执行" unavailable="WorkItem 数据暂不可用">
          {moving.map((item) => (
            <WorkButton key={item.id} item={item} onOpen={() => onOpenWorkItem(item)} />
          ))}
        </OverviewCard>

        <OverviewCard icon={unavailable.length ? AlertCircle : CircleDot}
          title="系统摘要" count={unavailable.length}
          tone={unavailable.length ? "var(--bad)" : "var(--ok)"}
          empty={completed == null ? "数据源均可达" : `数据源均可达 · 已验收 ${completed} 项`}>
          {unavailable.slice(0, 4).map(([name, source]) => (
            <button key={name} type="button" disabled={!onOpenSystem} onClick={onOpenSystem}
              aria-label={`查看${sourceLabel(name)}状态`}
              className="flex min-h-9 items-center justify-between gap-2 rounded-md px-1.5 text-left text-xs disabled:cursor-default"
              title={source.detail ?? `去系统与设置查看${sourceLabel(name)}状态`}>
              <span>{sourceLabel(name)}</span>
              <span className="flex items-center gap-1" style={{ color: "var(--bad)" }}>
                {sourceStateLabel(source)}<ArrowRight size={11} aria-hidden />
              </span>
            </button>
          ))}
        </OverviewCard>
      </div>
    </section>
  );
}

function OverviewCard({ icon: Icon, title, count, tone, empty, unavailable, children }: {
  icon: typeof CheckCircle2;
  title: string;
  count: number | null;
  tone: string;
  empty: string;
  unavailable?: string;
  children: React.ReactNode;
}) {
  return (
    <article className="grid content-start gap-2 rounded-xl border p-3.5" style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
      <header className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: "var(--ink)" }}>
          <Icon size={15} aria-hidden style={{ color: tone }} />{title}
        </div>
        <span className="mono text-xs" style={{ color: count == null ? "var(--warn)" : tone }}>{count ?? "—"}</span>
      </header>
      {count == null
        ? <p className="m-0 py-2 text-xs" style={{ color: "var(--warn)" }}>{unavailable ?? "数据暂不可用"}</p>
        : count === 0
          ? <p className="m-0 py-2 text-xs" style={{ color: "var(--muted)" }}>{empty}</p>
          : children}
    </article>
  );
}

function WorkButton({ item, onOpen }: { item: WorkItemProjection; onOpen: () => void }) {
  const state = item.execution_state === "awaiting-acceptance" ? "待验收"
    : item.execution_state === "blocked" ? "阻塞"
    : item.execution_state === "running" ? "执行中" : "待启动";
  return (
    <button type="button" onClick={onOpen}
      className="flex min-w-0 items-center gap-2 rounded-lg border px-2.5 py-2 text-left"
      style={{ borderColor: "var(--line)", color: "var(--ink)" }}>
      <span className="min-w-0 flex-1 truncate text-xs">{item.title}</span>
      <span className="oc-tag flex-none">{state}</span>
      <ArrowRight size={12} aria-hidden className="flex-none" />
    </button>
  );
}
