import type { McpRoleMap } from "@oc/contract/role-map";
import { parseManagedTeamTree, type TeamTreeSnapshot } from "@oc/contract/team-tree";
import { apiClient } from "./api-client";
import { currentPrincipal, operationReader } from "./views/client";
import { teamTree } from "./views/routes";
import type { TeamResourceDraft } from "@oc/contract/cockpit";

export interface TeamTasksetRequest {
  readonly skill: string;
  readonly tasks: readonly Record<string, unknown>[];
  readonly reviewed: boolean;
  readonly note?: string;
}

export interface TeamEvolutionRequest {
  readonly skill: string;
  readonly taskset_id: string;
  readonly backend?: string;
  readonly model?: string;
  readonly max_tasks?: number;
  readonly edit_budget?: number;
  readonly dry_run?: boolean;
}

export interface TeamRoutineRequest {
  readonly name: string;
  readonly skill: string;
  readonly taskset_id: string;
  readonly hour: number;
  readonly minute: number;
  readonly backend?: string;
  readonly model?: string;
  readonly max_tasks?: number;
  readonly edit_budget?: number;
}

function post<T>(path: string, body: unknown): Promise<T> {
  return apiClient.request<T>(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** Managed graph release state (C5); `null` when OC App runs the static Team. */
export interface GraphStatus {
  readonly mode: "managed";
  readonly graph_id: string;
  readonly state: "not_serving" | "preparing" | "failed" | "desired" | "active" | string;
  readonly committed_revision?: string;
  readonly desired_epoch?: string | null;
  readonly serving_epoch?: string | null;
  readonly generation_id?: string | null;
  readonly readiness?: string;
  readonly last_attempt?: readonly string[] | null;
  readonly last_error?: string | null;
}

export interface GraphRevision {
  readonly revision: string;
  readonly journal_seq: string;
  readonly type: string;
  readonly reason: string | null;
  readonly definition_digest: string;
}

export interface GraphHistory {
  readonly graph_id: string;
  readonly head: string;
  readonly revisions: readonly GraphRevision[];
}

export interface GraphDiff {
  readonly graph_id: string;
  readonly from: string;
  readonly to: string;
  readonly diff: Readonly<Record<string, readonly Record<string, unknown>[]>>;
}

export interface TeamGraphReview {
  readonly schema: "oc.team-graph-review/v1";
  readonly proposal_id: string;
  readonly review_digest: string;
  readonly subject_digest: string;
  readonly release_digest: string;
  readonly evaluation: Readonly<Record<string, unknown>>;
}

export interface TeamGraphReviewResult {
  readonly ok: boolean;
  readonly draft_id: string;
  readonly review: TeamGraphReview;
}

export const operationsApi = {
  drafts: (signal?: AbortSignal) => apiClient.get<{ readonly drafts: readonly TeamResourceDraft[] }>("/v1/team/drafts", signal),
  graphStatus: (signal?: AbortSignal) => apiClient.get<GraphStatus | null>("/v1/graph/status", signal),
  graphHistory: (limit = 50, signal?: AbortSignal) =>
    apiClient.get<GraphHistory>(`/v1/graph/history?limit=${encodeURIComponent(String(limit))}`, signal),
  graphDiff: (from: string, to: string, signal?: AbortSignal) =>
    apiClient.get<GraphDiff>(`/v1/graph/diff?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`, signal),
  graphRevert: (targetRevision: string, reason: string) =>
    post<Record<string, unknown>>("/v1/graph/revert", { target_revision: targetRevision, reason }),
  roleMap: (signal?: AbortSignal) => apiClient.get<McpRoleMap>("/v1/system/role-map", signal),
  teamTree: async (signal?: AbortSignal): Promise<TeamTreeSnapshot> => {
    const reader = operationReader();
    const principal = await currentPrincipal(signal);
    const tree = await teamTree(reader, principal.id, signal) as TeamTreeSnapshot;
    // The managed graph is the only Team authority; static Team trees are not accepted.
    if (tree.schema !== "oc.team-tree/2") throw new Error("Unsupported Team source");
    return parseManagedTeamTree(tree);
  },
  reviewDraftGraph: (id: string) =>
    post<TeamGraphReviewResult>("/v1/team/draft-graph/review", { draft_id: id }),
  decideDraft: async (id: string, decision: "approve" | "dismiss" | "revise", note = "", reviewedDigest = "") => {
    const result = await post<unknown>("/v1/team/draft-decision", {
      draft_id: id,
      decision,
      note: String(note).slice(0, 1000),
      ...(reviewedDigest ? { reviewed_digest: reviewedDigest } : {}),
    });
    return { draft_id: id, decision, result } as Record<string, unknown>;
  },
  submitTaskset: (request: TeamTasksetRequest) => post<Record<string, unknown>>("/v1/team/ops/tasksets", request),
  runEvolution: (request: TeamEvolutionRequest) => post<Record<string, unknown>>("/v1/team/ops/runs", request),
  promoteRun: (id: string, reason: string) => post<Record<string, unknown>>("/v1/team/ops/run/promote", { run_id: id, reason: String(reason).slice(0, 2000) }),
  createRoutine: (request: TeamRoutineRequest) => post<Record<string, unknown>>("/v1/team/ops/routines", request),
  changeRoutine: (id: string, action: "disable" | "restore" | "run", dryRun = false) =>
    post<Record<string, unknown>>(`/v1/team/ops/routine/${action}`, { routine_id: id, ...(action === "run" ? { dry_run: dryRun } : {}) }),
};
