import { resolveSurface, surfaceSupportsPlatform, type RouteSnapshot, type SurfacePlatform } from "@frontend/frontend-core";
import type { NavigationIconName } from "@/ui/enterprise";
import type { HomeComponentId } from "@oc/contract/home";

export type DomainId = "agent" | "projects" | "team" | "work" | "automation" | "system";
/** The module whose waiting items and unseen changes a navigation entry shows as a dot. */
export type AttentionModule = "project" | "work" | "team" | "automation" | "system";

export interface NavigationNode {
  readonly id: string;
  readonly label: string;
  readonly href: string;
  /** Show this module's waiting count, or its unseen-change dot, beside the entry. */
  readonly attention?: AttentionModule;
  readonly children?: readonly NavigationNode[];
  readonly component?: HomeComponentId;
}

export interface NavigationBranch extends NavigationNode {
  readonly id: DomainId;
  readonly icon: NavigationIconName;
  readonly children: readonly NavigationNode[];
}

export const navigationBranches: readonly NavigationBranch[] = [
  { id: "agent", label: "Agent", href: "/cockpit?v=agent", icon: "agent", component: "work", children: [
    { id: "agent-connections", label: "Agent 与连接", href: "/cockpit?v=agent" },
    { id: "agent-providers", label: "外部 Agent", href: "/cockpit?v=agent&agent_view=providers" },
    { id: "agent-knowledge", label: "知识同步", href: "/cockpit?v=agent&agent_view=knowledge" },
  ] },
  { id: "projects", label: "项目", href: "/cockpit?v=projects", icon: "projects", component: "projects", attention: "project", children: [] },
  { id: "team", label: "团队", href: "/cockpit?v=team", icon: "team", component: "expert_teams", attention: "team", children: [
    { id: "team-roles", label: "角色与能力", href: "/cockpit?v=team" },
    { id: "team-build", label: "能力建设", href: "/cockpit?v=team&team_area=build" },
    { id: "team-governance", label: "治理", href: "/cockpit?v=team&team_area=governance" },
    { id: "team-learning", label: "能力优化", href: "/cockpit?v=team&team_area=learning" },
  ] },
  { id: "work", label: "工作", href: "/cockpit?v=work", icon: "work", component: "work", attention: "work", children: [
    { id: "work-board", label: "看板", href: "/cockpit?v=work" },
    { id: "work-dag", label: "依赖图", href: "/cockpit?v=work&work_view=dag" },
  ] },
  // What happens while the person is not watching. It follows the five things
  // they own, and the product is complete without it.
  { id: "automation", label: "自动化", href: "/cockpit?v=automation", icon: "automation", component: "work", attention: "automation", children: [
    { id: "automation-router", label: "中控", href: "/cockpit?v=automation" },
    { id: "automation-messages", label: "消息", href: "/cockpit?v=automation&automation_view=messages", attention: "automation" },
    { id: "automation-running", label: "执行", href: "/cockpit?v=automation&automation_view=running" },
    { id: "automation-schedules", label: "定时", href: "/cockpit?v=automation&automation_view=schedules" },
  ] },
  { id: "system", label: "系统", href: "/cockpit?v=onboarding&connection_view=programs", icon: "system", attention: "system", children: [
    { id: "connections", label: "接入与权限", href: "/cockpit?v=onboarding&connection_view=programs" },
    { id: "integrations", label: "信息集成", href: "/cockpit?v=onboarding&system=integrations" },
    { id: "health", label: "健康", href: "/cockpit?v=onboarding&system=health" },
    { id: "infrastructure", label: "基础设施", href: "/cockpit?v=onboarding&system=infra" },
    { id: "files", label: "文件", href: "/cockpit?v=onboarding&system=files" },
    { id: "architecture", label: "架构", href: "/cockpit?v=onboarding&system=architecture", component: "projects" },
  ] },
] as const;

export const ALL_HOME_COMPONENTS: readonly HomeComponentId[] = ["core", "projects", "work", "expert_teams"];

function nodeOnPlatform(node: NavigationNode, platform: SurfacePlatform | undefined): boolean {
  return !platform || surfaceSupportsPlatform(resolveSurface(node.href).surfaceId, platform);
}

export function navigationBranchesFor(
  enabledComponents: ReadonlySet<HomeComponentId>,
  platform?: SurfacePlatform,
): readonly NavigationBranch[] {
  const filterNodes = (nodes: readonly NavigationNode[]): readonly NavigationNode[] => nodes
    .filter((node) => !node.component || enabledComponents.has(node.component))
    .map((node) => ({ ...node, ...(node.children ? { children: filterNodes(node.children) } : {}) }))
    .filter((node) => (node.children?.length ?? 0) > 0 || nodeOnPlatform(node, platform));
  return navigationBranches
    .filter((branch) => !branch.component || enabledComponents.has(branch.component))
    .map((branch) => ({ ...branch, children: filterNodes(branch.children) }))
    .filter((branch) => branch.children.length > 0 || nodeOnPlatform(branch, platform))
    .map((branch) => branch.children.length && !nodeOnPlatform(branch, platform)
      ? { ...branch, href: branch.children[0]!.href } : branch);
}

export function componentForSurface(surfaceId: string): HomeComponentId {
  if (surfaceId.startsWith("automation.") || surfaceId.startsWith("agent.") || surfaceId.startsWith("work.")) return "work";
  if (surfaceId.startsWith("team.")) return "expert_teams";
  if (surfaceId.startsWith("projects.") || surfaceId === "system.architecture") return "projects";
  return "core";
}

const domainByView: Readonly<Record<string, DomainId>> = {
  agent: "agent", projects: "projects", team: "team", work: "work", automation: "automation",
  onboarding: "system",
};

export function activeDomain(route: RouteSnapshot): DomainId {
  // 项目 is the home: an address without a view opens it.
  return route.params.v ? domainByView[route.params.v] ?? "projects" : "projects";
}

export function navigationNodeIsCurrent(item: NavigationNode, currentSurfaceId: string): boolean {
  if (item.children?.some((child) => navigationNodeIsCurrent(child, currentSurfaceId))) return true;
  const target = resolveSurface(item.href).surfaceId;
  if (target === currentSurfaceId) return true;
  if (item.id === "team-roles" && currentSurfaceId === "team.object") return true;
  return item.id === "work-board" && currentSurfaceId === "work.automation";
}

export const navigationLeafIsCurrent = navigationNodeIsCurrent;

function deepestCurrent(nodes: readonly NavigationNode[], currentSurfaceId: string): NavigationNode | undefined {
  for (const node of nodes) {
    const nested = deepestCurrent(node.children ?? [], currentSurfaceId);
    if (nested) return nested;
    if (navigationNodeIsCurrent(node, currentSurfaceId)) return node;
  }
  return undefined;
}

export function activeNavigationLeaf(branch: NavigationBranch, currentSurfaceId: string): NavigationNode | undefined {
  return deepestCurrent(branch.children, currentSurfaceId);
}

export function activeNavigationPath(branch: NavigationBranch, currentSurfaceId: string): readonly NavigationNode[] {
  const visit = (nodes: readonly NavigationNode[]): NavigationNode[] => {
    for (const node of nodes) {
      const childPath = visit(node.children ?? []);
      if (childPath.length) return [node, ...childPath];
      if (navigationNodeIsCurrent(node, currentSurfaceId)) return [node];
    }
    return [];
  };
  return visit(branch.children);
}
