import type { McpRoleMap } from "@oc/contract/role-map";
import { parseManagedTeamTree, type TeamTreeSnapshot } from "@oc/contract/team-tree";
import { apiClient } from "./api-client";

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

export const operationsApi = {
  roleMap: (signal?: AbortSignal) => apiClient.get<McpRoleMap>("/system/role-map", signal),
  teamTree: async (signal?: AbortSignal): Promise<TeamTreeSnapshot> => {
    const tree = await apiClient.request<TeamTreeSnapshot>("/team/tree", { cache: "no-store", ...(signal ? { signal } : {}) });
    if (tree.schema === "oc.team-tree/2") return parseManagedTeamTree(tree);
    if (tree.schema !== "oc.team-tree/1" || tree.roster.some((profile) => "graph_version" in profile)) throw new Error("Unsupported Team source");
    return tree;
  },
  decideDraft: (id: string, decision: "approve" | "dismiss" | "revise", note = "") =>
    post<Record<string, unknown>>(`/team/drafts/${encodeURIComponent(id)}/decision`, { decision, note }),
  submitTaskset: (request: TeamTasksetRequest) => post<Record<string, unknown>>("/team/ops/tasksets", request),
  runEvolution: (request: TeamEvolutionRequest) => post<Record<string, unknown>>("/team/ops/runs", request),
  promoteRun: (id: string, reason: string) => post<Record<string, unknown>>(`/team/ops/runs/${encodeURIComponent(id)}/promote`, { reason }),
  createRoutine: (request: TeamRoutineRequest) => post<Record<string, unknown>>("/team/ops/routines", request),
  changeRoutine: (id: string, action: "disable" | "restore" | "run", dryRun = false) =>
    post<Record<string, unknown>>(`/team/ops/routines/${encodeURIComponent(id)}/${action}`, action === "run" ? { dry_run: dryRun } : {}),
};
