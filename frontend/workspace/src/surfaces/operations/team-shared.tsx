import { patchRoute, type RoutePatch } from "@frontend/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { IdentityBand } from "@/ui";
import { ModuleActions } from "../actions";

export function currentPatch(patch: RoutePatch): string { return patchRoute(window.location.href, patch).href; }
export function replacePatch(patch: RoutePatch): void {
  window.history.replaceState(null, "", currentPatch(patch));
  window.dispatchEvent(new Event("cockpit-route-change"));
}
export function pushHref(href: string): void {
  window.history.pushState(null, "", href);
  window.dispatchEvent(new Event("cockpit-route-change"));
}
export function sourceState(page: SpacePage): "normal" | "partial" {
  return ["team", "team_resources", "team_drafts"].some((key) => page.sources[key] && !page.sources[key]!.ok) ? "partial" : "normal";
}
export function errorText(value: unknown): string { return value instanceof Error ? value.message : "Authority 没有完成这次操作。"; }

export function TeamIdentity({ page, lens, snapshot }: { readonly page: SpacePage; readonly lens: string; readonly snapshot?: import("@oc/contract/team-tree").ManagedTeamTreeSnapshot }) {
  const portal = page.team.portal;
  return <IdentityBand eyebrow={`Team / ${lens}`} title="团队能力系统" meta={snapshot
    ? <span>{snapshot.catalog.counts.role - 1} Role · {snapshot.catalog.counts.skill + snapshot.catalog.counts.tool} 成员实例 · {new Set(snapshot.roster.map((profile) => profile.division).filter(Boolean)).size} 职能 · accepted metadata</span>
    : <span>{portal?.stats.roles ?? page.team.roles} Role · {portal?.stats.resources ?? "—"} 资源 · {page.team.divisions.length} 职能</span>}
    actions={<ModuleActions module="team" />} />;
}

export function TeamUnavailable({ onRetry }: { readonly onRetry: () => void }) {
  return <section className="oc-m8-state" role="alert"><h1>团队声明没有到达</h1><p>不会用 Role 计数伪造资源门户。</p><button type="button" onClick={onRetry}>重新读取</button></section>;
}
