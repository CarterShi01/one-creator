import { resolveSurface, surfaceSupportsPlatform, type RouteSnapshot, type SurfacePlatform } from "@frontend/frontend-core";
import type { NavigationIconName } from "@/ui/enterprise";
import type { HomeComponentId } from "@oc/contract/home";
import { WORKSPACE_HOME_PATH } from "@/platform/product-entry";

export type DomainId = "today" | "chat" | "agent" | "space" | "system";

export interface NavigationNode {
  readonly id: string;
  readonly label: string;
  readonly href: string;
  readonly children?: readonly NavigationNode[];
  readonly component?: HomeComponentId;
}

export interface NavigationBranch extends NavigationNode {
  readonly id: DomainId;
  readonly icon: NavigationIconName;
  readonly children: readonly NavigationNode[];
}

export const navigationBranches: readonly NavigationBranch[] = [
  { id: "today", label: "消息", href: WORKSPACE_HOME_PATH, icon: "today", component: "work", children: [] },
  { id: "chat", label: "外部 Agent", href: "/cockpit?v=chat", icon: "chat", component: "work", children: [] },
  { id: "agent", label: "Agent", href: "/cockpit?v=agent", icon: "agent", component: "work", children: [
    { id: "agent-runtime", label: "运行中心", href: "/cockpit?v=agent" },
    { id: "agent-connections", label: "Agent 与连接", href: "/cockpit?v=agent&agent_view=connections" },
    { id: "agent-knowledge", label: "知识同步", href: "/cockpit?v=agent&agent_view=knowledge" },
    { id: "agent-automation", label: "自动化", href: "/cockpit?v=agent&agent_view=automation" },
  ] },
  { id: "space", label: "空间", href: "/cockpit?v=map&kind=projects", icon: "space", children: [
    { id: "projects", label: "项目", href: "/cockpit?v=map&kind=projects", component: "projects" },
    { id: "team", label: "团队", href: "/cockpit?v=map&kind=team", component: "expert_teams", children: [
      { id: "team-roles", label: "角色与能力", href: "/cockpit?v=map&kind=team" },
      { id: "team-build", label: "能力建设", href: "/cockpit?v=map&kind=team&team_area=build" },
      { id: "team-governance", label: "治理", href: "/cockpit?v=map&kind=team&team_area=governance" },
      { id: "team-learning", label: "能力优化", href: "/cockpit?v=map&kind=team&team_area=learning" },
    ] },
    { id: "notebook", label: "笔记", href: "/cockpit?v=notebook&notebook=source", component: "projects" },
    { id: "architecture", label: "架构", href: "/cockpit?v=map&kind=architecture", component: "projects" },
  ] },
  { id: "system", label: "系统", href: "/cockpit?v=onboarding&connection_view=programs", icon: "system", children: [
    { id: "connections", label: "接入与权限", href: "/cockpit?v=onboarding&connection_view=programs" },
    { id: "integrations", label: "信息集成", href: "/cockpit?v=onboarding&system=integrations" },
    { id: "health", label: "健康", href: "/cockpit?v=onboarding&system=health" },
    { id: "infrastructure", label: "基础设施", href: "/cockpit?v=onboarding&system=infra" },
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
    .map((branch) => {
      const children = filterNodes(branch.children);
      return {
        ...branch,
        href: branch.id === "space" && children[0] ? children[0].href : branch.href,
        children,
      };
    })
    .filter((branch) => branch.id !== "space" || branch.children.length > 0)
    .filter((branch) => branch.children.length > 0 || nodeOnPlatform(branch, platform))
    .map((branch) => branch.children.length && !nodeOnPlatform(branch, platform)
      ? { ...branch, href: branch.children[0]!.href } : branch);
}

export function componentForSurface(surfaceId: string): HomeComponentId {
  if (surfaceId === "today.attention" || surfaceId === "chat.conversation" || surfaceId.startsWith("agent.")) return "work";
  if (surfaceId.startsWith("space.team.")) return "expert_teams";
  if (surfaceId === "space.projects.index" || surfaceId.startsWith("space.project.")
      || surfaceId === "notebook" || surfaceId === "space.architecture") return "projects";
  return "core";
}

export function activeDomain(route: RouteSnapshot): DomainId {
  if (!route.params.v) return "today";
  if (route.params.v === "map" || route.params.v === "notebook") return "space";
  if (route.params.v === "onboarding") return "system";
  if (route.params.v === "chat" || route.params.v === "agent") return route.params.v;
  return "today";
}

export function navigationNodeIsCurrent(item: NavigationNode, currentSurfaceId: string): boolean {
  if (item.children?.some((child) => navigationNodeIsCurrent(child, currentSurfaceId))) return true;
  const target = resolveSurface(item.href).surfaceId;
  if (target === currentSurfaceId) return true;
  if (item.id === "notebook" && currentSurfaceId === "notebook") return true;
  if (item.id === "team-roles" && currentSurfaceId === "space.team.object") return true;
  if (item.id === "agent-automation" && currentSurfaceId.startsWith("agent.automation.")) return true;
  return item.id === "projects" && currentSurfaceId.startsWith("space.project.");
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
