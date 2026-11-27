import { lazy, Suspense, useEffect, useState } from "react";
import { formatRoute, resolveSurface, surfaceSupportsPlatform, type RouteSnapshot } from "@frontend/frontend-core";
import { AppSettingsSurface, AutomationHubSurface, ConnectionSurface, M6SystemSurface, ProjectsPage, appSettingsLabel } from "@/surfaces";
import { Skeleton, UnsupportedSurfaceHandoff } from "@/ui";
import { announceFirstPaint, useReadsSettled, useSeen } from "@/query";
import { breadcrumbFor, navigationBranches, type DomainId } from "@/app/navigation/navigation.model";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { currentSurfacePlatform, getWorkspacePresentation } from "@/platform/presentation";
import { navigateWorkspace } from "./workspace-route";
import { SurfaceErrorBoundary } from "./SurfaceErrorBoundary";

const M8OperationsSurface = lazy(() => import("@/surfaces/operations").then((module) => ({ default: module.M8OperationsSurface })));
const AgentPage = lazy(() => import("@/surfaces/agent").then((module) => ({ default: module.AgentPage })));
const WorkPage = lazy(() => import("@/surfaces/work").then((module) => ({ default: module.WorkPage })));
const UserCenterPage = lazy(() => import("@/surfaces/user-center/user-center-page").then((module) => ({ default: module.UserCenterPage })));
const ProjectTypesPage = lazy(() => import("@/surfaces/space/project-types-page").then((module) => ({ default: module.ProjectTypesPage })));
const ExpertMarketPage = lazy(() => import("@/surfaces/operations/expert-market-page").then((module) => ({ default: module.ExpertMarketPage })));

const ALL_READS: readonly unknown[] = [];

function SurfaceCodeLoading({ onLoading }: { readonly onLoading: (loading: boolean) => void }) {
  useEffect(() => { onLoading(true); return () => onLoading(false); }, [onLoading]);
  return <section className="oc-next-surface-loading"><Skeleton variant="page" label="正在载入工作面" /></section>;
}

export function SurfaceWorkspace({ route, active }: {
  readonly route: RouteSnapshot;
  readonly active: DomainId | null;
}) {
  const surface = resolveSurface(formatRoute(route));
  // A page with nothing left to wait for has painted: the shell's own secondary
  // reads (bell, navigation marks) may go. Pages with a primary read announce
  // this sooner themselves.
  const settled = useReadsSettled(ALL_READS);
  // A page whose code is still loading has not asked for anything yet.
  const [loadingCode, setLoadingCode] = useState(false);
  useEffect(() => {
    if (!settled || loadingCode) return;
    const timer = setTimeout(announceFirstPaint, 50);
    return () => clearTimeout(timer);
  }, [settled, loadingCode]);
  const crumbs = breadcrumbFor(navigationBranches, active, surface.surfaceId);
  const title = surface.surfaceId === "app.settings" ? appSettingsLabel() : crumbs.map((node) => node.label).join(" / ") || PRODUCT_NAME;
  const desktop = getWorkspacePresentation() === "desktop";
  // Opening 系统 clears its unseen-change dot (自动化 clears its own).
  useSeen("system", active === "system" ? "oc-app://system" : null);
  useEffect(() => {
    document.title = `${title} · ${PRODUCT_NAME}`;
    const restore = () => document.querySelector<HTMLElement>("[data-restoration-key='surface-title']")?.focus({ preventScroll: true });
    window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [title]);
  if (!surfaceSupportsPlatform(surface.surfaceId, currentSurfacePlatform())) {
    return <main className="oc-next-recovery" data-surface-platform-unavailable={surface.surfaceId}>
      <h1>{title}</h1>
      <p>请在客户端中使用此功能</p>
    </main>;
  }
  const isM5Space = surface.surfaceId.startsWith("projects.");
  const isAutomation = surface.surfaceId.startsWith("automation.");
  const isM6System = ["system.overview", "system.files", "system.members", "system.health"].includes(surface.surfaceId);
  const isM8Operations = surface.surfaceId.startsWith("team.") || surface.surfaceId === "system.architecture";
  const isAgent = surface.surfaceId.startsWith("agent.");
  const isAppSettings = surface.surfaceId === "app.settings";
  const isConnection = surface.surfaceId === "app.connection";
  const isWork = surface.surfaceId.startsWith("work.");
  const isUser = surface.surfaceId.startsWith("user.");
  const fallback = <SurfaceCodeLoading onLoading={setLoadingCode} />;
  const props = { surfaceId: surface.surfaceId, route, onNavigate: navigateWorkspace };
  return <div className="oc-next-surface" data-workspace-surface={surface.surfaceId}>
    {!desktop ? <header className="oc-next-mobile-bar"><strong>{title}</strong></header> : null}
    <SurfaceErrorBoundary resetKey={formatRoute(route)}>{isAppSettings ? <AppSettingsSurface route={route} onNavigate={navigateWorkspace} />
      : isConnection ? <ConnectionSurface onNavigate={navigateWorkspace} />
      : isUser ? <Suspense fallback={fallback}><UserCenterPage {...props} /></Suspense>
      : surface.surfaceId === "projects.types" ? <Suspense fallback={fallback}><ProjectTypesPage route={route} onNavigate={navigateWorkspace} /></Suspense>
      : surface.surfaceId === "team.market" ? <Suspense fallback={fallback}><ExpertMarketPage route={route} onNavigate={navigateWorkspace} /></Suspense>
      : isAgent ? <Suspense fallback={fallback}><AgentPage {...props} /></Suspense>
      : isWork ? <Suspense fallback={fallback}><WorkPage {...props} /></Suspense>
      : isM8Operations ? <Suspense fallback={fallback}><M8OperationsSurface {...props} /></Suspense>
      : isAutomation ? <AutomationHubSurface {...props} showBrowserPushSetup={!desktop} />
      : isM6System ? <M6SystemSurface {...props} />
      : isM5Space ? <ProjectsPage {...props} />
      : <UnsupportedSurfaceHandoff title={title} reason="这个产品面尚未开放。当前位置已保留，请从可用导航继续。" />}</SurfaceErrorBoundary>
  </div>;
}
