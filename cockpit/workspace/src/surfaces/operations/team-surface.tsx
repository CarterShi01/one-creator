import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import { operationsQueries, spaceQueries } from "@/query";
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
  const isCapability = objectRaw.startsWith("skill:") || objectRaw.startsWith("tool:");
  const page = useQuery({ ...spaceQueries.page(), enabled: !isObject || isCapability });
  const objectPage = useQuery({ ...spaceQueries.resource(objectKind, objectId), enabled: isObject && !isCapability && Boolean(objectId) });
  const roleMap = useQuery({ ...operationsQueries.teamTree(), enabled: isObject && isCapability });
  const staticRoleMap = useQuery({ ...operationsQueries.roleMap(), enabled: isObject && isCapability && roleMap.data?.schema === "oc.team-tree/1" });
  const query = isObject && !isCapability ? objectPage : page;
  const capabilityPending = isObject && isCapability && (roleMap.isPending || (roleMap.data?.schema === "oc.team-tree/1" && staticRoleMap.isPending));
  const capabilityError = isObject && isCapability && (roleMap.isError || staticRoleMap.isError);
  if (query.isPending || capabilityPending) return <section className="oc-m8-state" aria-busy="true"><span>TEAM COMPOSITION</span><h1>正在组合团队工作面</h1></section>;
  if (query.isError || capabilityError) return <section className="oc-m8-state" role="alert"><span>TEAM FAILURE</span><h1>团队工作面没有载入</h1><p>{errorText(query.error ?? roleMap.error ?? staticRoleMap.error)}</p><button type="button" onClick={() => { void query.refetch(); if (isCapability) { void roleMap.refetch(); if (roleMap.data?.schema === "oc.team-tree/1") void staticRoleMap.refetch(); } }}>重新读取</button></section>;
  if (!query.data!.team.portal) return <TeamUnavailable onRetry={() => void query.refetch()} />;
  if (isObject && isCapability && roleMap.data?.schema === "oc.team-tree/2") return <section className="oc-m8-state" role="alert"><span>ACCEPTED REFERENCE REQUIRED</span><h1>旧名称链接不选择 managed 节点</h1><p>请从当前授权 Team 目录选择准确 node / generation ref；不会回退静态 Role Map。</p><button type="button" onClick={() => onNavigate("/cockpit?v=map&kind=team")}>打开当前 Team</button></section>;
  if (isObject) return <TeamObject page={query.data!} {...(staticRoleMap.data ? { roleMap: staticRoleMap.data } : {})} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.build") return <BuildLens page={page.data!} taskId={route.params.team_task ?? ""} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.governance") return <ReviewLens page={page.data!} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.learning") return <RunLens page={page.data!} onNavigate={onNavigate} />;
  return <TeamPanorama page={page.data!} route={route} onNavigate={onNavigate} />;
}
