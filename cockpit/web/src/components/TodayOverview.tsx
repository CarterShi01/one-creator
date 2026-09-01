import { AlertCircle, ArrowRight, CheckCircle2, CircleDot, Radio } from "lucide-react";
import type { CockpitOverview } from "../../../contract/experience";
import { cockpitRouteForRef } from "../refs";
import { actionabilityOf } from "../attention";
import { sourceLabel, sourceStateLabel } from "../source-labels";
import { sourceOwnerRoute } from "../source-route";
import { RouteLink } from "./RouteLink";

export function TodayOverview({ page, onOpenMessages }: {
  page: CockpitOverview;
  onOpenMessages?: (lens: "decide" | "know") => void;
}) {
  const urgent = page.messages.filter((item) => actionabilityOf(item) === "decide");
  const informational = page.messages.filter((item) => actionabilityOf(item) === "know");
  const unavailable = Object.entries(page.sources).filter(([, source]) => !source.ok);
  const mainlineRoute = page.focus.mainline_ref ? cockpitRouteForRef(page.focus.mainline_ref) : null;
  const mainline = page.focus.mainline || "尚未设置主线";

  return (
    <section className="oc-today-orientation" aria-label="今日方向与状态">
      <div className="oc-today-mainline">
        <span className="oc-eyebrow">当前主线</span>
        {mainlineRoute ? (
          <RouteLink className="oc-today-mainline-link" route={mainlineRoute} title="打开当前主线对象">
            <strong>{mainline}</strong><ArrowRight size={17} aria-hidden />
          </RouteLink>
        ) : <strong className="oc-today-mainline-title">{mainline}</strong>}
        <p>所有新消息先用这条主线判断优先级；主线之外的工作不自动获得今天的注意力。</p>

        <div className="oc-today-week">
          <span className="oc-eyebrow">本周推进</span>
          {page.focus.weekly.length ? (
            <ol>{page.focus.weekly.map((item, index) => <li key={`${index}:${item}`}><span>{index + 1}</span>{item}</li>)}</ol>
          ) : <p>尚未设置本周重点。</p>}
        </div>
      </div>

      <aside className="oc-today-pulse" aria-label="今日状态脉搏">
        <button type="button" className="oc-today-pulse-row" onClick={() => onOpenMessages?.("decide")}>
          <CheckCircle2 size={16} aria-hidden style={{ color: urgent.length ? "var(--warn)" : "var(--ok)" }} />
          <span><strong>{urgent.length}</strong><small>需要你判断</small></span><ArrowRight size={14} aria-hidden />
        </button>
        <button type="button" className="oc-today-pulse-row" onClick={() => onOpenMessages?.("know")}>
          <Radio size={16} aria-hidden style={{ color: "var(--accent)" }} />
          <span><strong>{informational.length}</strong><small>状态更新</small></span><ArrowRight size={14} aria-hidden />
        </button>
        <div className="oc-today-pulse-row" data-static>
          {unavailable.length ? <AlertCircle size={16} aria-hidden style={{ color: "var(--bad)" }} />
            : <CircleDot size={16} aria-hidden style={{ color: "var(--ok)" }} />}
          <span><strong>{unavailable.length}</strong><small>{unavailable.length ? "不可用来源" : "来源全部可达"}</small></span>
        </div>

        {unavailable.length > 0 && <div className="oc-today-source-list">
          {unavailable.slice(0, 4).map(([name, source]) => (
            <RouteLink key={name} route={sourceOwnerRoute(name) ?? {
              v: "onboarding", system: "health", source: name,
            }} title={source.detail ?? `去系统与设置查看${sourceLabel(name)}状态`}>
              <span>{sourceLabel(name)}</span>
              <span style={{ color: "var(--bad)" }}>{sourceStateLabel(source)}</span>
            </RouteLink>
          ))}
        </div>}

        {page.focus.notdoing.length > 0 && <div className="oc-today-boundary">
          <span className="oc-eyebrow">本周不做</span>
          <p>{page.focus.notdoing.join(" · ")}</p>
        </div>}
      </aside>
    </section>
  );
}
