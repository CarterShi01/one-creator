import { useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { patchRoute, type RoutePatch } from "@frontend/frontend-core";
import type { SpacePage } from "@oc/contract/experience";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { queryKeys } from "@/query";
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
  return ["team", "team_resources", "team_drafts", "team_ops"].some((key) => page.sources[key] && !page.sources[key]!.ok) ? "partial" : "normal";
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

export function OperationShell({ page, lens, children }: { readonly page: SpacePage; readonly lens: string; readonly children: ReactNode; readonly onNavigate: (href: string) => void }) {
  const routeArea = lens === "review" ? "governance" : lens === "run" ? "learning" : lens;
  const label = lens === "build" ? "能力建设" : lens === "review" ? "治理" : "学习任务";
  return <F5DenseOperations label={`团队${label}`} state={sourceState(page)} route={{ canonicalHref: `/cockpit?v=team&team_area=${routeArea}`, restorationKey: `team-${lens}-title` }} identity={<TeamIdentity page={page} lens={label} />} primary={<div className="oc-m8-ops" id={`team-${lens}-title`} tabIndex={-1}>{children}</div>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations + operations" }, { label: "Writes", value: "receipt-bound" }]} />} />;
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
  const graph = record(envelope.graph);
  const native = record(graph?.native);
  const id = String(audit?.receipt_id ?? value.run_id ?? envelope.run_id ?? value.taskset_id ?? envelope.taskset_id
    ?? value.routine_id ?? envelope.routine_id ?? value.draft_id ?? envelope.draft_id
    ?? run?.run_id ?? taskset?.taskset_id ?? routine?.routine_id ?? "Authority confirmed");
  if (draft?.status === "approved") {
    if (graph?.outbox === "requested") {
      const serving = native?.desired === true ? "发布已进入 desired" : "发布请求已登记";
      return `批准已记录 · ${id} · 精确 Graph 已提交；${serving}`;
    }
    const digest = typeof decisionResult?.approved_digest === "string" ? ` · ${decisionResult.approved_digest}` : "";
    return `批准已记录 · ${id} · 精确 Graph 已批准，等待 Authority 发布${digest}`;
  }
  if (draft?.status === "dismissed") return `驳回已记录 · ${id} · Team 声明未变更`;
  if (draft?.status === "revision_requested") return `退回修订 · ${id} · Team 声明未变更`;
  return `${action} · ${id}`;
}

export function useTeamAction() {
  const client = useQueryClient();
  const [receipt, setReceipt] = useState("");
  const mutation = useMutation({
    mutationFn: async (input: { label: string; refresh?: boolean; run: () => Promise<Record<string, unknown>> }) => ({ label: input.label, refresh: input.refresh !== false, value: await input.run() }),
    onSuccess: ({ label, refresh, value }) => {
      setReceipt(receiptText(label, value));
      // The authority write is complete when its receipt arrives. Refresh the
      // read projection in the background so a slow optional source cannot
      // keep every subsequent action disabled after a successful mutation.
      if (refresh) void client.invalidateQueries({ queryKey: queryKeys.space.page() });
    },
  });
  return { mutation, receipt, setReceipt };
}
