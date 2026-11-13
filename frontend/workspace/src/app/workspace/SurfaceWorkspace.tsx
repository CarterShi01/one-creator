import { lazy, Suspense, useEffect } from "react";
import { formatRoute, resolveSurface, surfaceSupportsPlatform, type RouteSnapshot } from "@frontend/frontend-core";
import type { HomeComponentId } from "@oc/contract/home";
import { M5SpaceSurface, M6SystemSurface, M6TodaySurface } from "@/surfaces";
import { UnsupportedSurfaceHandoff } from "@/ui";
import { activeNavigationLeaf, componentForSurface, navigationBranches, type DomainId } from "@/app/navigation/navigation.model";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { currentSurfacePlatform, getWorkspacePresentation } from "@/platform/presentation";
import { AccountSettingsLink } from "@/app/chrome/official-links";
import { navigateWorkspace } from "./workspace-route";
import { SurfaceErrorBoundary } from "./SurfaceErrorBoundary";
import { registerCommands } from "../commands";
import { queryClient } from "../../query/client";

const M8OperationsSurface = lazy(() => import("@/surfaces/operations").then((module) => ({ default: module.M8OperationsSurface })));
const AgentSurface = lazy(() => import("@/surfaces/agent").then((module) => ({ default: module.AgentSurface })));
const WorkSurface = lazy(() => import("@/surfaces/work").then((module) => ({ default: module.WorkSurface })));

export function SurfaceWorkspace({ route, active, enabledComponents }: {
  readonly route: RouteSnapshot;
  readonly active: DomainId;
  readonly enabledComponents: ReadonlySet<HomeComponentId>;
}) {
  const surface = resolveSurface(formatRoute(route));
  const domain = navigationBranches.find((item) => item.id === active) ?? navigationBranches[0]!;
  const item = activeNavigationLeaf(domain, surface.surfaceId);
  const title = item ? `${domain.label} / ${item.label}` : domain.label;
  const requiredComponent = componentForSurface(surface.surfaceId);
  const desktop = getWorkspacePresentation() === "desktop";
  useEffect(() => registerCommands("resource", [{
    id: "resource.refresh", label: "重新读取", group: "surface",
    run: () => queryClient.invalidateQueries(),
  }]), []);
  useEffect(() => {
    document.title = `${title} · ${PRODUCT_NAME}`;
    const restore = () => document.querySelector<HTMLElement>("[data-restoration-key='surface-title']")?.focus({ preventScroll: true });
    window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [title]);
  if (!enabledComponents.has(requiredComponent)) {
    const componentName = requiredComponent === "expert_teams" ? "团队"
      : requiredComponent === "projects" ? "项目" : requiredComponent === "work" ? "工作" : "核心";
    return <main className="oc-next-recovery" data-component-hidden={requiredComponent}>
      <h1>「{componentName}」在这个 OC 里已隐藏</h1>
      <p>数据仍然保留。在账户设置里重新启用后，导航会恢复，你也可以回到这里。</p>
      <AccountSettingsLink>去账户设置启用</AccountSettingsLink>
    </main>;
  }
  if (!surfaceSupportsPlatform(surface.surfaceId, currentSurfacePlatform())) {
    return <main className="oc-next-recovery" data-surface-platform-unavailable={surface.surfaceId}>
      <h1>{title}</h1>
      <p>请在客户端中使用此功能</p>
    </main>;
  }
  const isM5Space = surface.surfaceId.startsWith("projects.");
  const isToday = surface.surfaceId === "today.attention";
  const isM6System = ["system.connections", "system.integrations", "system.health", "system.files"].includes(surface.surfaceId);
  const isM8Operations = surface.surfaceId.startsWith("team.") || surface.surfaceId === "system.architecture" || surface.surfaceId === "system.infrastructure";
  const isAgent = surface.surfaceId.startsWith("agent.");
  const isWork = surface.surfaceId.startsWith("work.");
  const fallback = <section className="oc-next-recovery" aria-busy="true"><h1>正在载入工作面</h1><p>当前位置与服务端权限保持不变。</p></section>;
  const props = { surfaceId: surface.surfaceId, route, onNavigate: navigateWorkspace };
  return <div className="oc-next-surface" data-workspace-surface={surface.surfaceId}>
    {!desktop ? <header className="oc-next-mobile-bar"><strong>{title}</strong></header> : null}
    <SurfaceErrorBoundary resetKey={formatRoute(route)}>{isAgent ? <Suspense fallback={fallback}><AgentSurface {...props} /></Suspense>
      : isWork ? <Suspense fallback={fallback}><WorkSurface {...props} /></Suspense>
      : isM8Operations ? <Suspense fallback={fallback}><M8OperationsSurface {...props} /></Suspense>
      : isToday ? <M6TodaySurface route={route} onNavigate={navigateWorkspace} showBrowserPushSetup={!desktop} />
      : isM6System ? <M6SystemSurface {...props} />
      : isM5Space ? <M5SpaceSurface {...props} />
      : <UnsupportedSurfaceHandoff title={title} reason="这个产品面尚未开放。当前位置已保留，请从可用导航继续。" />}</SurfaceErrorBoundary>
  </div>;
}
