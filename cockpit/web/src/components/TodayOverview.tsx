import { AlertCircle, CheckCircle2, CircleDot, Radio } from "lucide-react";
import type { CockpitOverview } from "../../../contract/experience";
import { sourceLabel, sourceStateLabel } from "../source-labels";

export function TodayOverview({ page, onOpenSystem }: {
  page: CockpitOverview;
  onOpenSystem?: () => void;
}) {
  const urgent = page.messages.filter((item) => item.severity === "critical" || item.severity === "high");
  const informational = page.messages.filter((item) => item.severity === "info");
  const unavailable = Object.entries(page.sources).filter(([, source]) => !source.ok);

  return (
    <section className="mb-5 grid gap-3" aria-labelledby="today-title">
      <header className="oc-page-head">
        <div>
          <h1 id="today-title" className="oc-page-title">今日</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
            Project Task 在项目工作台管理；这里集中显示需要注意的消息和系统状态。
          </p>
        </div>
        <span className="oc-tag" title="当前主线">
          {!page.sources.focus?.ok ? "主线源不可用" : page.focus.mainline || "尚未设置主线"}
        </span>
      </header>

      <div className="grid gap-3 md:grid-cols-3">
        <OverviewCard icon={CheckCircle2} title="需要判断" count={urgent.length}
          tone={urgent.length ? "var(--warn)" : "var(--ok)"}
          empty="没有高优先级消息" />
        <OverviewCard icon={Radio} title="状态消息" count={informational.length}
          tone="var(--accent)" empty="当前没有状态消息" />
        <OverviewCard icon={unavailable.length ? AlertCircle : CircleDot}
          title="系统摘要" count={unavailable.length}
          tone={unavailable.length ? "var(--bad)" : "var(--ok)"}
          empty="数据源均可达">
          {unavailable.slice(0, 4).map(([name, source]) => (
            <button key={name} type="button" disabled={!onOpenSystem} onClick={onOpenSystem}
              className="flex min-h-9 items-center justify-between gap-2 rounded-md px-1.5 text-left text-xs disabled:cursor-default"
              title={source.detail ?? `去系统与设置查看${sourceLabel(name)}状态`}>
              <span>{sourceLabel(name)}</span>
              <span style={{ color: "var(--bad)" }}>{sourceStateLabel(source)}</span>
            </button>
          ))}
        </OverviewCard>
      </div>
    </section>
  );
}

function OverviewCard({ icon: Icon, title, count, tone, empty, children }: {
  icon: typeof CheckCircle2;
  title: string;
  count: number;
  tone: string;
  empty: string;
  children?: React.ReactNode;
}) {
  return (
    <article className="grid content-start gap-2 rounded-xl border p-3.5"
      style={{ borderColor: "var(--line)", background: "var(--panel2)" }}>
      <header className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[13px] font-semibold">
          <Icon size={15} aria-hidden style={{ color: tone }} />{title}
        </div>
        <span className="mono text-xs" style={{ color: tone }}>{count}</span>
      </header>
      {count === 0
        ? <p className="m-0 py-2 text-xs" style={{ color: "var(--muted)" }}>{empty}</p>
        : children}
    </article>
  );
}
