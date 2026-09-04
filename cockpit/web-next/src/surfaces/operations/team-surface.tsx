import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import { spaceQueries } from "@/query";
import { BuildLens, ReviewLens, RunLens } from "./team-operations";
import { TeamObject } from "./team-object";
import { TeamPanorama } from "./team-panorama";
import { errorText, TeamUnavailable } from "./team-shared";

interface TeamSurfaceProps {
  readonly surfaceId: string;
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
}

export function M8TeamSurface({ surfaceId, route, onNavigate }: TeamSurfaceProps) {
  const objectRaw = route.params.obj ?? "";
  const objectKind = objectRaw.startsWith("role:") ? "role" : "team-resource";
  const objectId = objectRaw.split(":").slice(1).join(":");
  const isObject = surfaceId === "space.team.object";
  const page = useQuery({ ...spaceQueries.page(), enabled: !isObject });
  const objectPage = useQuery({ ...spaceQueries.resource(objectKind, objectId), enabled: isObject && Boolean(objectId) });
  const query = isObject ? objectPage : page;
  if (query.isPending) return <section className="oc-m8-state" aria-busy="true"><span>TEAM COMPOSITION</span><h1>正在组合团队工作面</h1></section>;
  if (query.isError) return <section className="oc-m8-state" role="alert"><span>TEAM FAILURE</span><h1>团队工作面没有载入</h1><p>{errorText(query.error)}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;
  if (!query.data!.team.portal) return <TeamUnavailable onRetry={() => void query.refetch()} />;
  if (isObject) return <TeamObject page={objectPage.data!} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.build") return <BuildLens page={page.data!} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.review") return <ReviewLens page={page.data!} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.run") return <RunLens page={page.data!} onNavigate={onNavigate} />;
  return <TeamPanorama page={page.data!} route={route} onNavigate={onNavigate} />;
}
