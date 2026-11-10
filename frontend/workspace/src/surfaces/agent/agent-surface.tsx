import type { RouteSnapshot } from "@frontend/frontend-core";
import { PageTabs } from "@/ui";
import { AutomationSurface } from "./automation-surface";
import { AutopilotSurface } from "./autopilot-surface";
import { DispatchSurface } from "./dispatch-surface";
import { AgentConnectionsSurface } from "./agent-connections";
import { AgentKnowledgeSurface } from "./agent-knowledge";
import "./agent-surface.css";

function AgentTabs({ current, onNavigate }: { readonly current: "runtime" | "connections" | "autopilot" | "knowledge" | "automation"; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="Agent 工作视角" level="domain" current={current} onNavigate={onNavigate} items={[
    { id: "runtime", label: "任务派发", href: "/cockpit?v=agent" },
    { id: "connections", label: "Agent 与连接", href: "/cockpit?v=agent&agent_view=connections" },
    { id: "autopilot", label: "自动驾驶", href: "/cockpit?v=agent&agent_view=autopilot" },
    { id: "knowledge", label: "知识同步", href: "/cockpit?v=agent&agent_view=knowledge" },
    { id: "automation", label: "自动化", href: "/cockpit?v=agent&agent_view=automation" },
  ]} />;
}

export function AgentSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const navigateAgentHref = (href: string) => onNavigate(href.startsWith("/?") ? `/cockpit?${href.slice(2)}` : href);
  if (surfaceId === "agent.connections") return <AgentConnectionsSurface route={route} navigation={<AgentTabs current="connections" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.autopilot") return <AutopilotSurface navigation={<AgentTabs current="autopilot" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.knowledge") return <AgentKnowledgeSurface route={route} navigation={<AgentTabs current="knowledge" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.automation.schedules") return <AutomationSurface route={route} navigation={<AgentTabs current="automation" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  return <DispatchSurface navigation={<AgentTabs current="runtime" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
}
