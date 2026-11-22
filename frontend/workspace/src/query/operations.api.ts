import type { McpRoleMap } from "@oc/contract/role-map";
import { parseManagedTeamTree, type TeamRoster, type TeamTreeSnapshot } from "@oc/contract/team-tree";
import { apiClient } from "./api-client";
import { currentPrincipal, operationReader } from "./views/client";
import { teamTree } from "./views/routes";
import type { TeamResourceDraft } from "@oc/contract/cockpit";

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

export const operationsApi = {
  drafts: (signal?: AbortSignal) => apiClient.get<{ readonly drafts: readonly TeamResourceDraft[] }>("/v1/team/drafts", signal),
  graphStatus: (signal?: AbortSignal) => apiClient.get<GraphStatus | null>("/v1/graph/status", signal),
  graphHistory: (limit = 50, signal?: AbortSignal) =>
    apiClient.get<GraphHistory>(`/v1/graph/history?limit=${encodeURIComponent(String(limit))}`, signal),
  graphDiff: (from: string, to: string, signal?: AbortSignal) =>
    apiClient.get<GraphDiff>(`/v1/graph/diff?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`, signal),
  /** Revisions that changed one node (a member), oldest first. */
  nodeHistory: (nodeId: string, signal?: AbortSignal) =>
    apiClient.get<{ readonly graph_id: string; readonly node_id: string; readonly revisions: readonly string[] }>(
      `/v1/graph/node-history?node_id=${encodeURIComponent(nodeId)}`, signal),
  /** Revert the graph, or only `nodeIds`, to `targetRevision` (a person: one decision commits and publishes). */
  graphRevert: (targetRevision: string, reason: string, nodeIds?: readonly string[]) =>
    post<Record<string, unknown>>("/v1/graph/revert", { target_revision: targetRevision, reason, ...(nodeIds?.length ? { node_ids: nodeIds } : {}) }),
  roleMap: (signal?: AbortSignal) => apiClient.get<McpRoleMap>("/v1/system/role-map", signal),
  teamTree: async (signal?: AbortSignal): Promise<TeamTreeSnapshot> => {
    const reader = operationReader();
    const principal = await currentPrincipal(signal);
    const tree = await teamTree(reader, principal.id, signal) as TeamTreeSnapshot;
    // The managed graph is the only Team authority; static Team trees are not accepted.
    if (tree.schema !== "oc.team-tree/2") throw new Error("Unsupported Team source");
    return parseManagedTeamTree(tree);
  },
  /** Members plus 「培养中」 candidates computed from pending add_profile drafts. */
  /** A person's Team draft (`oc.team-graph-draft/1` body); it waits in Review until decided. */
  createDraft: (draft: {
    readonly kind: string; readonly target_scope: "role" | "resource"; readonly name: string;
    readonly title: string; readonly reason: string; readonly body: string; readonly effect?: string;
  }) => post<{ readonly ok: boolean; readonly draft: TeamResourceDraft }>("/v1/team/drafts", draft),
  roster: (signal?: AbortSignal) => apiClient.get<TeamRoster>("/v1/team/roster", signal),
  /**
   * The one approval path (page, phone and Agent): approving reviews the exact
   * change on the server when no digest is passed, then commits and publishes it.
   */
  decideDraft: async (id: string, decision: "approve" | "dismiss" | "revise", note = "", reviewedDigest = "") => {
    const result = await post<unknown>("/v1/team/draft-decision", {
      draft_id: id,
      decision,
      note: String(note).slice(0, 1000),
      ...(reviewedDigest ? { reviewed_digest: reviewedDigest } : {}),
    });
    return { draft_id: id, decision, result } as Record<string, unknown>;
  },
};
