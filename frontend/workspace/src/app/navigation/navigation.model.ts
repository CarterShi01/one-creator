import { resolveSurface, surfaceSupportsPlatform, type RouteSnapshot, type SurfacePlatform } from "@frontend/frontend-core";
import type { NavigationIconName } from "@/ui/enterprise";

export type DomainId = "agent" | "projects" | "team" | "work" | "automation" | "system" | "user";
/** The module whose waiting items and unseen changes a navigation entry shows as a dot. */
export type AttentionModule = "project" | "work" | "team" | "automation" | "system";

export interface NavigationNode {
  readonly id: string;
  readonly label: string;
  readonly href: string;
  /** Show this module's waiting count, or its unseen-change dot, beside the entry. */
  readonly attention?: AttentionModule;
  readonly children?: readonly NavigationNode[];
}

export interface NavigationBranch extends NavigationNode {
  readonly id: DomainId;
  readonly icon: NavigationIconName;
  readonly children: readonly NavigationNode[];
}

// 工作 remains one board; the dependency graph belongs to a selected task.
export const navigationBranches: readonly NavigationBranch[] = [
  { id: "agent", label: "Agent", href: "/cockpit?v=agent", icon: "agent", children: [] },
  { id: "projects", label: "项目", href: "/cockpit?v=projects", icon: "projects", attention: "project", children: [
    { id: "projects-all", label: "全部项目", href: "/cockpit?v=projects", attention: "project" },
    { id: "projects-types", label: "类型管理", href: "/cockpit?v=projects&project_view=types" },
  ] },
  { id: "team", label: "团队", href: "/cockpit?v=team", icon: "team", attention: "team", children: [
    { id: "team-mine", label: "我的团队", href: "/cockpit?v=team", attention: "team" },
    { id: "team-market", label: "专家市场", href: "/cockpit?v=team&team_view=market" },
  ] },
  { id: "work", label: "工作", href: "/cockpit?v=work", icon: "work", attention: "work", children: [] },
  // What happens while the person is not watching. It follows the five things
  // they own, and the product is complete without it.
  { id: "automation", label: "自动化", href: "/cockpit?v=automation", icon: "automation", attention: "automation", children: [
    { id: "automation-router", label: "中控", href: "/cockpit?v=automation" },
    { id: "automation-messages", label: "消息", href: "/cockpit?v=automation&automation_view=messages", attention: "automation" },
    { id: "automation-running", label: "执行", href: "/cockpit?v=automation&automation_view=running" },
    { id: "automation-schedules", label: "定时", href: "/cockpit?v=automation&automation_view=schedules" },
  ] },
  { id: "system", label: "运行中心", href: "/cockpit?v=system", icon: "system", attention: "system", children: [
    { id: "system-overview", label: "概览", href: "/cockpit?v=system" },
    { id: "system-files", label: "文件", href: "/cockpit?v=system&system=files" },
    { id: "system-members", label: "成员", href: "/cockpit?v=system&system=members" },
    { id: "system-status", label: "运行状态", href: "/cockpit?v=system&system=health" },
  ] },
  // Sharing has no unread contract yet; never borrow Automation's attention dot.
  { id: "user", label: "用户中心", href: "/cockpit?v=user", icon: "account", children: [
    { id: "user-inbox", label: "收件箱", href: "/cockpit?v=user" },
    { id: "user-sent", label: "发件箱", href: "/cockpit?v=user&user_view=sent" },
    { id: "user-account", label: "账号信息", href: "/cockpit?v=user&user_view=account" },
    { id: "user-bindings", label: "账号绑定", href: "/cockpit?v=user&user_view=bindings" },
  ] },
] as const;

/**
 * Pages of this application rather than of the host. They are not in the
 * sidebar tree: 应用设置 sits at the bottom left, 连接 opens from the host
 * mark at the top left. Their breadcrumb is their own name.
 */
export interface ApplicationPage { readonly id: string; readonly label: string; readonly href: string }
export const applicationPages: Readonly<Record<string, ApplicationPage>> = {
  "app.settings": { id: "app-settings", label: "应用设置", href: "/cockpit?v=settings" },
  "app.connection": { id: "app-connection", label: "连接", href: "/cockpit?v=connection" },
};

/** The breadcrumb of the current page: module / page, or an application page alone. */
export function breadcrumbFor(branches: readonly NavigationBranch[], active: DomainId | null, surfaceId: string): readonly NavigationNode[] {
  const page = applicationPages[surfaceId];
  if (page) return [page];
  const branch = active ? branches.find((item) => item.id === active) : undefined;
  return branch ? [branch, ...activeNavigationPath(branch, surfaceId)] : [];
}

function nodeOnPlatform(node: NavigationNode, platform: SurfacePlatform | undefined): boolean {
  return !platform || surfaceSupportsPlatform(resolveSurface(node.href).surfaceId, platform);
}

export function navigationBranchesFor(platform?: SurfacePlatform): readonly NavigationBranch[] {
  const filterNodes = (nodes: readonly NavigationNode[]): readonly NavigationNode[] => nodes
    .map((node) => ({ ...node, ...(node.children ? { children: filterNodes(node.children) } : {}) }))
    .filter((node) => (node.children?.length ?? 0) > 0 || nodeOnPlatform(node, platform));
  return navigationBranches
    .map((branch) => ({ ...branch, children: filterNodes(branch.children) }))
    .filter((branch) => branch.children.length > 0 || nodeOnPlatform(branch, platform))
    .map((branch) => branch.children.length && !nodeOnPlatform(branch, platform)
      ? { ...branch, href: branch.children[0]!.href } : branch);
}

const domainByView: Readonly<Record<string, DomainId>> = {
  agent: "agent", projects: "projects", team: "team", work: "work", automation: "automation",
  system: "system", user: "user",
};

export function activeDomain(route: RouteSnapshot): DomainId | null {
  // 应用设置 and 连接 belong to no module of the sidebar.
  if (route.params.v === "settings" || route.params.v === "connection") return null;
  // 项目 is the home: an address without a view opens it.
  return route.params.v ? domainByView[route.params.v] ?? "projects" : "projects";
}

export function navigationNodeIsCurrent(item: NavigationNode, currentSurfaceId: string): boolean {
  if (item.children?.some((child) => navigationNodeIsCurrent(child, currentSurfaceId))) return true;
  const target = resolveSurface(item.href).surfaceId;
  if (target === currentSurfaceId) return true;
  if (item.id === "team" && currentSurfaceId === "team.object") return true;
  if (item.id === "team-mine" && currentSurfaceId === "team.object") return true;
  if (item.id === "projects-all" && currentSurfaceId === "projects.overview") return true;
  if (item.id === "work" && currentSurfaceId.startsWith("work.")) return true;
  if (item.id === "agent" && currentSurfaceId.startsWith("agent.")) return true;
  return item.id === "system-status" && currentSurfaceId === "system.architecture";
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
