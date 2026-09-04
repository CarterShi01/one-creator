import { resolveSurface, type RouteSnapshot } from "@cockpit/frontend-core";
import type { NavigationIconName } from "@/ui/enterprise";

export type DomainId = "today" | "assistant" | "workbench" | "space" | "knowledge" | "system";

export interface NavigationLeaf {
  readonly id: string;
  readonly label: string;
  readonly href: string;
  readonly description: string;
}

export interface NavigationBranch {
  readonly id: DomainId;
  readonly label: string;
  readonly href: string;
  readonly description: string;
  readonly icon: NavigationIconName;
  readonly children: readonly NavigationLeaf[];
}

export const navigationBranches: readonly NavigationBranch[] = [
  { id: "today", label: "今日", href: "/", description: "分诊与注意力", icon: "today", children: [] },
  { id: "assistant", label: "助理", href: "/?v=assistant", description: "对话与自动化", icon: "assistant", children: [
    { id: "chat", label: "对话", href: "/?v=assistant", description: "Resident Assistant" },
    { id: "automation", label: "自动化", href: "/?v=assistant&assistant=automation", description: "计划与运行记录" },
    { id: "capabilities", label: "能力与连接", href: "/?v=assistant&assistant=capabilities", description: "Skill、MCP 与 Plugin" },
  ] },
  { id: "workbench", label: "工作台", href: "/?v=workbench", description: "运行与执行", icon: "workbench", children: [
    { id: "center", label: "运行中心", href: "/?v=workbench", description: "运行资源" },
    { id: "execution", label: "执行台", href: "/?v=workbench&workbench=execution", description: "Session 与 Provider" },
  ] },
  { id: "space", label: "空间", href: "/?v=map&kind=projects", description: "目标、项目、团队、基础设施", icon: "space", children: [
    { id: "goals", label: "目标", href: "/?v=map&kind=goals", description: "方向与差距" },
    { id: "projects", label: "项目", href: "/?v=map&kind=projects", description: "工作与证据" },
    { id: "team", label: "团队", href: "/?v=map&kind=team", description: "能力与治理" },
    { id: "infra", label: "基础设施", href: "/?v=map&kind=infra", description: "机器与连接" },
  ] },
  { id: "knowledge", label: "知识", href: "/?v=memory", description: "记忆与笔记", icon: "knowledge", children: [
    { id: "memory", label: "记忆", href: "/?v=memory", description: "可追溯知识" },
    { id: "notebook", label: "笔记", href: "/?v=memory&knowledge=notebook", description: "人的只读材料" },
  ] },
  { id: "system", label: "系统", href: "/?v=onboarding", description: "连接、文件、健康与架构", icon: "system", children: [
    { id: "connections", label: "连接", href: "/?v=onboarding", description: "账号与 Hand" },
    { id: "files", label: "文件", href: "/?v=onboarding&system=files", description: "Storage Desk" },
    { id: "health", label: "健康", href: "/?v=onboarding&system=health", description: "来源与新鲜度" },
    { id: "architecture", label: "架构", href: "/?v=onboarding&system=map", description: "角色与运行边界" },
  ] },
] as const;

export function activeDomain(route: RouteSnapshot): DomainId {
  if (!route.params.v) return "today";
  if (route.params.v === "map") return "space";
  if (route.params.v === "memory") return "knowledge";
  if (route.params.v === "onboarding") return "system";
  if (route.params.v === "assistant" || route.params.v === "workbench") return route.params.v;
  return "today";
}

export function navigationLeafIsCurrent(item: NavigationLeaf, currentSurfaceId: string): boolean {
  const target = resolveSurface(item.href).surfaceId;
  if (target === currentSurfaceId) return true;
  return item.id === "projects" && currentSurfaceId.startsWith("space.project.");
}

export function activeNavigationLeaf(branch: NavigationBranch, currentSurfaceId: string): NavigationLeaf | undefined {
  return branch.children.find((item) => navigationLeafIsCurrent(item, currentSurfaceId));
}
