import type { RouteSnapshot } from "@frontend/frontend-core";
import { PageTabs } from "@/ui";
import { AgentConnectionsSurface } from "./agent-connections";
import { AgentKnowledgeSurface } from "./agent-knowledge";
import { ProviderSurface } from "./provider-surface";
import "./agent-surface.css";

type AgentView = "connections" | "providers" | "knowledge";

/**
 * Agent answers one question: who can reach this space. What those Agents do
 * while the person is not watching (running work, machines, schedules) lives
 * under 自动化.
 *
 * The same sub-items as the Agent branch of the application navigation.
 */
export const AGENT_VIEWS: readonly { readonly id: AgentView; readonly label: string; readonly href: string }[] = [
  { id: "connections", label: "Agent 与连接", href: "/cockpit?v=agent" },
  { id: "providers", label: "外部 Agent", href: "/cockpit?v=agent&agent_view=providers" },
  { id: "knowledge", label: "知识同步", href: "/cockpit?v=agent&agent_view=knowledge" },
];

function AgentTabs({ current, onNavigate }: { readonly current: AgentView; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="Agent 工作视角" level="domain" current={current} onNavigate={onNavigate} items={AGENT_VIEWS} />;
}

export function AgentSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const navigateAgentHref = (href: string) => onNavigate(href.startsWith("/?") ? `/cockpit?${href.slice(2)}` : href);
  if (surfaceId === "agent.providers") return <section className="oc-agent-providers"><AgentTabs current="providers" onNavigate={navigateAgentHref} /><ProviderSurface route={route} onNavigate={navigateAgentHref} /></section>;
  if (surfaceId === "agent.knowledge") return <AgentKnowledgeSurface route={route} navigation={<AgentTabs current="knowledge" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  return <AgentConnectionsSurface route={route} navigation={<AgentTabs current="connections" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
}
