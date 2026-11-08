import { lazy, Suspense, useEffect } from "react";
import { formatRoute, resolveSurface, surfaceSupportsPlatform, type RouteSnapshot } from "@frontend/frontend-core";
import type { HomeComponentId } from "@oc/contract/home";
import { M5SpaceSurface, M6SystemSurface, M6TodaySurface, NotebookSurface, ProviderObservationSurface } from "@/surfaces";
import { UnsupportedSurfaceHandoff } from "@/ui";
import { activeNavigationLeaf, componentForSurface, navigationBranches, type DomainId } from "@/app/navigation/navigation.model";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { currentSurfacePlatform, getWorkspacePresentation } from "@/platform/presentation";
import { AccountSettingsLink } from "@/app/chrome/official-links";
import { navigateWorkspace } from "./workspace-route";

const M8OperationsSurface = lazy(() => import("@/surfaces/operations").then((module) => ({ default: module.M8OperationsSurface })));
const AgentSurface = lazy(() => import("@/surfaces/agent").then((module) => ({ default: module.AgentSurface })));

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
  useEffect(() => {
    document.title = `${title} · ${PRODUCT_NAME}`;
    const restore = () => document.querySelector<HTMLElement>("[data-restoration-key='surface-title']")?.focus({ preventScroll: true });
    window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [title]);
  if (!enabledComponents.has(requiredComponent)) {
    const componentName = requiredComponent === "expert_teams" ? "Expert Teams"
      : requiredComponent === "projects" ? "Projects" : requiredComponent === "work" ? "Work" : "Core";
    return <main className="oc-next-recovery" data-component-hidden={requiredComponent}>
      {!desktop ? <span>COMPONENT HIDDEN</span> : null}<h1>{componentName} is hidden in this Workspace.</h1>
      <p>Your data is still present. Enable the Component in Account settings to restore its navigation and return here.</p>
      <AccountSettingsLink>Manage Components in Account settings</AccountSettingsLink>
    </main>;
  }
  if (!surfaceSupportsPlatform(surface.surfaceId, currentSurfacePlatform())) {
    return <main className="oc-next-recovery" data-surface-platform-unavailable={surface.surfaceId}>
      <h1>{title}</h1>
      <p>请在客户端中使用此功能</p>
    </main>;
  }
  const isM5Space = surface.surfaceId === "space.projects.index" || surface.surfaceId.startsWith("space.project.");
  const isToday = surface.surfaceId === "today.attention";
  const isNotebook = surface.surfaceId === "notebook";
  const isM6System = surface.surfaceId === "system.connections" || surface.surfaceId === "system.integrations" || surface.surfaceId === "system.health";
  const isProviderObservation = surface.surfaceId === "chat.conversation";
  const isM8Operations = surface.surfaceId.startsWith("space.team.") || surface.surfaceId === "space.architecture" || surface.surfaceId === "system.infrastructure";
  const isAgent = surface.surfaceId.startsWith("agent.");
  const fallback = <section className="oc-next-recovery" aria-busy="true"><h1>正在载入工作面</h1><p>当前位置与服务端权限保持不变。</p></section>;
  const props = { surfaceId: surface.surfaceId, route, onNavigate: navigateWorkspace };
  return <div className={`oc-next-surface${isAgent ? " oc-next-surface--workbench" : ""}`} data-workspace-surface={surface.surfaceId}>
    {!desktop ? <header className="oc-next-mobile-bar"><strong>{title}</strong><span>{isAgent ? "AGENT" : isM8Operations ? "M8" : isProviderObservation ? "PROVIDER" : isToday || isNotebook || isM6System ? "M6" : isM5Space ? "M5" : "NEXT"}</span></header> : null}
    {isAgent ? <Suspense fallback={fallback}><AgentSurface {...props} /></Suspense>
      : isM8Operations ? <Suspense fallback={fallback}><M8OperationsSurface {...props} /></Suspense>
      : isProviderObservation ? <ProviderObservationSurface {...props} />
      : isToday ? <M6TodaySurface route={route} onNavigate={navigateWorkspace} showBrowserPushSetup={!desktop} />
      : isNotebook ? <NotebookSurface {...props} />
      : isM6System ? <M6SystemSurface {...props} />
      : isM5Space ? <M5SpaceSurface {...props} />
      : <UnsupportedSurfaceHandoff title={title} reason="这个产品面尚未开放。当前位置已保留，请从可用导航继续。" />}
  </div>;
}
