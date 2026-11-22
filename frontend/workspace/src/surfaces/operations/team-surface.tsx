import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { spaceQueries, useSeen } from "@/query";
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
  const isObject = surfaceId === "team.object";
  // Everything in the Team area shares one "an Agent changed something" dot.
  useSeen("team", "oc-app://team");
  const page = useQuery({ ...spaceQueries.page(), enabled: !isObject });
  const objectPage = useQuery({ ...spaceQueries.resource(objectKind, objectId), enabled: isObject && Boolean(objectId) });
  const query = isObject ? objectPage : page;
  if (query.isPending) return <section className="oc-m8-state" aria-busy="true"><h1>正在组合团队工作面</h1></section>;
  if (query.isError) return <section className="oc-m8-state" role="alert"><h1>团队工作面没有载入</h1><p>{errorText(query.error)}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;
  if (!query.data!.team.portal) return <TeamUnavailable onRetry={() => void query.refetch()} />;
  if (isObject) return <TeamObject page={query.data!} route={route} onNavigate={onNavigate} />;
  return <TeamPanorama page={page.data!} route={route} onNavigate={onNavigate} />;
}
