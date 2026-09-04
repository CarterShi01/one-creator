import type { RouteSnapshot } from "@cockpit/frontend-core";
import { RuntimeCenterSurface } from "./center-surface";
import { WorkbenchExecutionSurface } from "./execution-surface";
import "./workbench-surface.css";

export function M9WorkbenchSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  return surfaceId === "workbench.execution" ? <WorkbenchExecutionSurface route={route} onNavigate={onNavigate} /> : <RuntimeCenterSurface route={route} onNavigate={onNavigate} />;
}
