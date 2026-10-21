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
  const rows = [["panorama", "Role 目录", "/?v=map&kind=team"], ["build", "能力建设", "/?v=map&kind=team&lens=build"], ["review", "审核", "/?v=map&kind=team&lens=review"], ["run", "任务", "/?v=map&kind=team&lens=run"]] as const;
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
  const record = (candidate: unknown) => candidate && typeof candidate === "object" ? candidate as Record<string, unknown> : null;
  const envelope = record(value.result) ?? value;
  const audit = record(value.audit) ?? record(envelope.audit);
  const taskset = record(value.taskset) ?? record(envelope.taskset);
  const run = record(value.run) ?? record(envelope.run);
  const routine = record(value.routine) ?? record(envelope.routine);
  const draft = record(value.draft) ?? record(envelope.draft);
  const decisionResult = record(envelope.result);
  const id = String(audit?.receipt_id ?? value.run_id ?? envelope.run_id ?? value.taskset_id ?? envelope.taskset_id
    ?? value.routine_id ?? envelope.routine_id ?? value.draft_id ?? envelope.draft_id
    ?? run?.run_id ?? taskset?.taskset_id ?? routine?.routine_id ?? "Authority confirmed");
  if (draft?.status === "approved") {
    const appliesTo = typeof decisionResult?.applies_to === "string" ? ` · 目标 ${decisionResult.applies_to}` : "";
    return `批准已记录 · ${id} · 尚未应用 Team 声明；下一步：提交 PR / apply${appliesTo}`;
  }
  if (draft?.status === "dismissed") return `驳回已记录 · ${id} · Team 声明未变更`;
  if (draft?.status === "revision_requested") return `退回修订 · ${id} · Team 声明未变更`;
  return `${action} · ${id}`;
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
