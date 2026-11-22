import type { RouteSnapshot } from "@frontend/frontend-core";
import { M8ArchitectureSurface } from "./architecture-surface";
import { M8InfraSurface } from "./infra-surface";
import { TeamPage } from "./team-page";
import "./operations-surface.css";

export function M8OperationsSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "system.architecture") return <M8ArchitectureSurface route={route} onNavigate={onNavigate} />;
  if (surfaceId === "system.infrastructure") return <M8InfraSurface route={route} onNavigate={onNavigate} />;
  return <TeamPage surfaceId={surfaceId} route={route} onNavigate={onNavigate} />;
}
