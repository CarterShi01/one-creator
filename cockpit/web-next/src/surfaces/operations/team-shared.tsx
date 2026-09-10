import { useState, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { patchRoute, type RoutePatch } from "@cockpit/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { queryKeys } from "@/query";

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
  return ["team", "team_resources", "team_drafts", "team_ops"].some((key) => page.sources[key] && !page.sources[key]!.ok) ? "partial" : "normal";
}
export function errorText(value: unknown): string { return value instanceof Error ? value.message : "Authority 没有完成这次操作。"; }

export function TeamTabs({ current, onNavigate }: { readonly current: string; readonly onNavigate: (href: string) => void }) {
  const rows = [["panorama", "能力全景", "/?v=map&kind=team"], ["build", "能力建设", "/?v=map&kind=team&lens=build"], ["review", "审核", "/?v=map&kind=team&lens=review"], ["run", "任务", "/?v=map&kind=team&lens=run"]] as const;
  return <PageTabs label="团队工作面" current={current} items={rows.map(([id, label, href]) => ({ id, label, href }))} onNavigate={onNavigate} />;
}

export function TeamIdentity({ page, lens }: { readonly page: SpacePage; readonly lens: string }) {
  const portal = page.team.portal;
  return <IdentityBand eyebrow={`Space · Team / ${lens}`} title="团队能力系统" meta={<span>{portal?.stats.roles ?? page.team.roles} Role · {portal?.stats.resources ?? "—"} 资源 · {page.team.divisions.length} 职能</span>} />;
}

export function TeamUnavailable({ onRetry }: { readonly onRetry: () => void }) {
  return <section className="oc-m8-state" role="alert"><span>TEAM AUTHORITY</span><h1>团队声明没有到达</h1><p>不会用 Role 计数伪造资源门户。</p><button type="button" onClick={onRetry}>重新读取</button></section>;
}

export function OperationShell({ page, lens, children, onNavigate }: { readonly page: SpacePage; readonly lens: string; readonly children: ReactNode; readonly onNavigate: (href: string) => void }) {
  return <F5DenseOperations label={`团队${lens}`} state={sourceState(page)} route={{ canonicalHref: `/?v=map&kind=team&lens=${lens}`, restorationKey: `team-${lens}-title` }} identity={<TeamIdentity page={page} lens={lens} />} tertiaryNavigation={<TeamTabs current={lens} onNavigate={onNavigate} />} primary={<div className="oc-m8-ops" id={`team-${lens}-title`} tabIndex={-1}>{children}</div>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations + operations" }, { label: "Writes", value: "receipt-bound" }]} />} />;
}

function receiptText(action: string, value: Record<string, unknown>): string {
  const audit = value.audit && typeof value.audit === "object" ? value.audit as Record<string, unknown> : null;
  const taskset = value.taskset && typeof value.taskset === "object" ? value.taskset as Record<string, unknown> : null;
  const run = value.run && typeof value.run === "object" ? value.run as Record<string, unknown> : null;
  const routine = value.routine && typeof value.routine === "object" ? value.routine as Record<string, unknown> : null;
  return `${action} · ${String(audit?.receipt_id ?? value.run_id ?? value.taskset_id ?? value.routine_id ?? value.draft_id
    ?? run?.run_id ?? taskset?.taskset_id ?? routine?.routine_id ?? "Authority confirmed")}`;
}

export function useTeamAction() {
  const client = useQueryClient();
  const [receipt, setReceipt] = useState("");
  const mutation = useMutation({
    mutationFn: async (input: { label: string; run: () => Promise<Record<string, unknown>> }) => ({ label: input.label, value: await input.run() }),
    onSuccess: async ({ label, value }) => {
      setReceipt(receiptText(label, value));
      await client.invalidateQueries({ queryKey: queryKeys.space.page() });
    },
  });
  return { mutation, receipt, setReceipt };
}
