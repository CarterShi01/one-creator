import type { RouteSnapshot } from "@frontend/frontend-core";
import { PageTabs } from "@/ui";
import { AgentRuntimeSurface } from "./agent-runtime";
import { AutomationSurface } from "./automation-surface";
import { AutopilotSurface } from "./autopilot-surface";
import { AgentConnectionsSurface } from "./agent-connections";
import { AgentKnowledgeSurface } from "./agent-knowledge";
import { ProviderSurface } from "./provider-surface";
import "./agent-surface.css";

type AgentView = "runtime" | "connections" | "providers" | "autopilot" | "knowledge" | "automation";

/** The same sub-items as the Agent branch of the application navigation. */
export const AGENT_VIEWS: readonly { readonly id: AgentView; readonly label: string; readonly href: string }[] = [
  { id: "runtime", label: "运行", href: "/cockpit?v=agent" },
  { id: "connections", label: "Agent 与连接", href: "/cockpit?v=agent&agent_view=connections" },
  { id: "providers", label: "外部 Agent", href: "/cockpit?v=agent&agent_view=providers" },
  { id: "autopilot", label: "自动驾驶", href: "/cockpit?v=agent&agent_view=autopilot" },
  { id: "knowledge", label: "知识同步", href: "/cockpit?v=agent&agent_view=knowledge" },
  { id: "automation", label: "自动化", href: "/cockpit?v=agent&agent_view=automation" },
];

function AgentTabs({ current, onNavigate }: { readonly current: AgentView; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="Agent 工作视角" level="domain" current={current} onNavigate={onNavigate} items={AGENT_VIEWS} />;
}

export function AgentSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const navigateAgentHref = (href: string) => onNavigate(href.startsWith("/?") ? `/cockpit?${href.slice(2)}` : href);
  if (surfaceId === "agent.connections") return <AgentConnectionsSurface route={route} navigation={<AgentTabs current="connections" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.providers") return <section className="oc-agent-providers"><AgentTabs current="providers" onNavigate={navigateAgentHref} /><ProviderSurface route={route} onNavigate={navigateAgentHref} /></section>;
  if (surfaceId === "agent.autopilot") return <AutopilotSurface navigation={<AgentTabs current="autopilot" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.knowledge") return <AgentKnowledgeSurface route={route} navigation={<AgentTabs current="knowledge" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.automation.schedules") return <AutomationSurface route={route} navigation={<AgentTabs current="automation" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  return <AgentRuntimeSurface navigation={<AgentTabs current="runtime" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
}
