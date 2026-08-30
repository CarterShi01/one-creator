import { AlertCircle, CheckCircle2, CircleDot, Radio } from "lucide-react";
import type { CockpitOverview } from "../../../contract/experience";
import { sourceLabel, sourceStateLabel } from "../source-labels";
import { cockpitRouteForRef } from "../refs";
import { sourceOwnerRoute } from "../source-route";
import { RouteLink } from "./RouteLink";

export function TodayOverview({ page, onOpenMessages }: {
  page: CockpitOverview;
  onOpenMessages?: (lens: "decide" | "know") => void;
}) {
  const urgent = page.messages.filter((item) => item.severity === "critical" || item.severity === "high");
  const informational = page.messages.filter((item) => item.severity === "info");
  const unavailable = Object.entries(page.sources).filter(([, source]) => !source.ok);
  const mainlineRoute = page.focus.mainline_ref ? cockpitRouteForRef(page.focus.mainline_ref) : null;

  return (
    <section className="mb-5 grid gap-3" aria-labelledby="today-title">
      <header className="oc-page-head">
        <div>
          <h1 id="today-title" className="oc-page-title">今日</h1>
          <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>
            Project Task 在项目工作台管理；这里集中显示需要注意的消息和系统状态。
          </p>
        </div>
        {!page.sources.focus?.ok ? <span className="oc-tag" title="当前主线">主线源不可用</span>
          : mainlineRoute ? <RouteLink className="oc-tag" route={mainlineRoute} title="打开当前主线对象">
              {page.focus.mainline || "尚未设置主线"} →
            </RouteLink>
            : <span className="oc-tag" title="当前主线">{page.focus.mainline || "尚未设置主线"}</span>}
      </header>

      <div className="grid gap-3 md:grid-cols-3">
        <OverviewCard icon={CheckCircle2} title="需要判断" count={urgent.length}
          tone={urgent.length ? "var(--warn)" : "var(--ok)"}
          empty="没有高优先级消息" onOpen={() => onOpenMessages?.("decide")} />
        <OverviewCard icon={Radio} title="状态消息" count={informational.length}
          tone="var(--accent)" empty="当前没有状态消息" onOpen={() => onOpenMessages?.("know")} />
        <OverviewCard icon={unavailable.length ? AlertCircle : CircleDot}
          title="系统摘要" count={unavailable.length}
          tone={unavailable.length ? "var(--bad)" : "var(--ok)"}
          empty="数据源均可达">
          {unavailable.slice(0, 4).map(([name, source]) => (
            <RouteLink key={name} route={sourceOwnerRoute(name) ?? {
              v: "onboarding", system: "health", source: name,
            }} className="flex min-h-9 items-center justify-between gap-2 rounded-md px-1.5 text-left text-xs"
              title={source.detail ?? `去系统与设置查看${sourceLabel(name)}状态`}>
              <span>{sourceLabel(name)}</span>
              <span style={{ color: "var(--bad)" }}>{sourceStateLabel(source)}</span>
            </RouteLink>
          ))}
        </OverviewCard>
      </div>
    </section>
  );
}

function OverviewCard({ icon: Icon, title, count, tone, empty, children, onOpen }: {
  icon: typeof CheckCircle2;
  title: string;
  count: number;
  tone: string;
  empty: string;
  children?: React.ReactNode;
  onOpen?: () => void;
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
      {count > 0 && onOpen && !children && (
        <button type="button" className="oc-more" onClick={onOpen}>
          <span>查看对应消息</span><span aria-hidden>→</span>
        </button>
      )}
      {count === 0
        ? <p className="m-0 py-2 text-xs" style={{ color: "var(--muted)" }}>{empty}</p>
        : children}
    </article>
  );
}
