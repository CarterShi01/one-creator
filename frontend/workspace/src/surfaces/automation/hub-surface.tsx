import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { PageTabs } from "@/ui";
import { hubQueries } from "@/query";
import { MessagesSurface, messagesHref } from "./messages-surface";
import { RouterSurface } from "./router-surface";
import { RunningSurface, runningHref } from "./running-surface";
import { SchedulesSurface } from "./schedules-surface";
import { ROUTER_HREF, schedulesHref, StartStrip } from "./start-strip";

type HubView = "router" | "messages" | "running" | "schedules";

/** The same sub-items as the 自动化 branch of the application navigation. */
function HubTabs({ current, onNavigate }: { readonly current: HubView; readonly onNavigate: (href: string) => void }) {
  const waiting = useQuery(hubQueries.attention()).data?.modules.automation.waiting;
  return <>
    <PageTabs label="自动化" level="domain" current={current} onNavigate={onNavigate} items={[
      { id: "router", label: "中控", href: ROUTER_HREF },
      { id: "messages", label: "消息", href: messagesHref({}), badge: waiting },
      { id: "running", label: "执行", href: runningHref() },
      { id: "schedules", label: "定时", href: schedulesHref() },
    ]} />
    <StartStrip onNavigate={onNavigate} runningHref={runningHref()} />
  </>;
}

/**
 * 自动化: what happens while the person is not watching. Who keeps watch (中控),
 * what waits for them (消息), who is doing the work (执行) and when things are
 * done (定时). Each page stays useful when the other parts are not set up.
 */
export function AutomationHubSurface({ surfaceId, route, onNavigate, showBrowserPushSetup = true }: {
  readonly surfaceId: string;
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
  readonly showBrowserPushSetup?: boolean;
}) {
  const tabs = (current: HubView) => <HubTabs current={current} onNavigate={onNavigate} />;
  if (surfaceId === "automation.messages") return <MessagesSurface route={route} navigation={tabs("messages")} onNavigate={onNavigate} showBrowserPushSetup={showBrowserPushSetup} />;
  if (surfaceId === "automation.running") return <RunningSurface project={route.params.project ?? ""} navigation={tabs("running")} onNavigate={onNavigate} />;
  if (surfaceId === "automation.schedules") return <SchedulesSurface route={route} navigation={tabs("schedules")} onNavigate={onNavigate} />;
  return <RouterSurface navigation={tabs("router")} onNavigate={onNavigate} />;
}
