import { resolveSurface, type RouteSnapshot } from "@cockpit/frontend-core";
import type { NavigationIconName } from "@/ui/enterprise";

export type DomainId = "today" | "assistant" | "workbench" | "space" | "knowledge" | "system";

export interface NavigationLeaf {
  readonly id: string;
  readonly label: string;
  readonly href: string;
}

export interface NavigationBranch {
  readonly id: DomainId;
  readonly label: string;
  readonly href: string;
  readonly icon: NavigationIconName;
  readonly children: readonly NavigationLeaf[];
}

export const navigationBranches: readonly NavigationBranch[] = [
  { id: "today", label: "消息", href: "/", icon: "today", children: [] },
  { id: "assistant", label: "助理", href: "/?v=assistant", icon: "assistant", children: [
    { id: "chat", label: "对话", href: "/?v=assistant" },
    { id: "automation", label: "自动化", href: "/?v=assistant&assistant=automation" },
    { id: "capabilities", label: "能力与连接", href: "/?v=assistant&assistant=capabilities" },
  ] },
  { id: "workbench", label: "工作台", href: "/?v=workbench", icon: "workbench", children: [
    { id: "center", label: "运行中心", href: "/?v=workbench" },
    { id: "execution", label: "执行现场", href: "/?v=workbench&workbench=execution" },
  ] },
  { id: "space", label: "空间", href: "/?v=map&kind=projects", icon: "space", children: [
    { id: "goals", label: "目标", href: "/?v=map&kind=goals" },
    { id: "projects", label: "项目", href: "/?v=map&kind=projects" },
    { id: "tasks", label: "任务", href: "/?v=map&kind=tasks" },
    { id: "team", label: "团队", href: "/?v=map&kind=team" },
    { id: "memory", label: "记忆", href: "/?v=map&kind=memory" },
    { id: "architecture", label: "架构", href: "/?v=map&kind=architecture" },
  ] },
  { id: "knowledge", label: "知识", href: "/?v=memory&knowledge=files", icon: "knowledge", children: [
    { id: "files", label: "文件", href: "/?v=memory&knowledge=files" },
    { id: "notebook", label: "笔记", href: "/?v=memory&knowledge=notebook&notebook=source" },
  ] },
  { id: "system", label: "系统", href: "/?v=onboarding", icon: "system", children: [
    { id: "connections", label: "连接", href: "/?v=onboarding" },
    { id: "health", label: "健康", href: "/?v=onboarding&system=health" },
    { id: "infrastructure", label: "基础设施", href: "/?v=onboarding&system=infra" },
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
