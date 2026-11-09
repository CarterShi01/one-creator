import type { RouteSnapshot } from "@frontend/frontend-core";
import { PageTabs } from "@/ui";
import { AutomationSurface } from "./automation-surface";
import { RuntimeCenterSurface } from "../workbench/center-surface";
import { WorkbenchExecutionSurface } from "../workbench/execution-surface";
import { AgentConnectionsSurface } from "./agent-connections";
import { AgentKnowledgeSurface } from "./agent-knowledge";
import "../workbench/workbench-surface.css";
import "./agent-surface.css";

function AgentTabs({ current, onNavigate }: { readonly current: "runtime" | "connections" | "knowledge" | "automation"; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="Agent 工作视角" level="domain" current={current} onNavigate={onNavigate} items={[
    { id: "runtime", label: "运行中心", href: "/cockpit?v=agent" },
    { id: "connections", label: "Agent 与连接", href: "/cockpit?v=agent&agent_view=connections" },
    { id: "knowledge", label: "知识同步", href: "/cockpit?v=agent&agent_view=knowledge" },
    { id: "automation", label: "自动化", href: "/cockpit?v=agent&agent_view=automation" },
  ]} />;
}

function AutomationNavigation({ current, onNavigate }: { readonly current: "projects" | "schedules"; readonly onNavigate: (href: string) => void }) {
  return <div className="oc-agent-navigation-stack"><AgentTabs current="automation" onNavigate={onNavigate} /><PageTabs label="自动化类型" current={current} onNavigate={onNavigate} items={[
    { id: "projects", label: "项目自动执行", href: "/cockpit?v=agent&agent_view=automation" },
    { id: "schedules", label: "定时任务", href: "/cockpit?v=agent&agent_view=automation&automation_view=schedules" },
  ]} /></div>;
}

export function AgentSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const navigateAgentHref = (href: string) => onNavigate(href.startsWith("/?") ? `/cockpit?${href.slice(2)}` : href);
  if (surfaceId === "agent.execution") return <WorkbenchExecutionSurface route={route} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.connections") return <AgentConnectionsSurface route={route} navigation={<AgentTabs current="connections" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.knowledge") return <AgentKnowledgeSurface route={route} navigation={<AgentTabs current="knowledge" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.automation.schedules") return <AutomationSurface route={route} navigation={<AutomationNavigation current="schedules" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  if (surfaceId === "agent.automation.projects") return <RuntimeCenterSurface route={route} mode="automation" navigation={<AutomationNavigation current="projects" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
  return <RuntimeCenterSurface route={route} mode="runtime" navigation={<AgentTabs current="runtime" onNavigate={navigateAgentHref} />} onNavigate={navigateAgentHref} />;
}
