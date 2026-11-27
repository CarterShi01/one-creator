import type { ProjectTask, TaskBoardColumnPage, TaskContextView, TaskDagPage, TaskMutationRequest,
  TaskCommentPage, TaskInputBinding, TaskInputCandidate, TaskInputsView } from "@oc/contract/task";
import type { LeaseControlAction } from "@oc/contract/work-dispatch";
import { apiClient } from "./api-client";
import { operationReader } from "./views/client";
import { mutateWorkTask, readTaskDag, taskBoardColumnPage, taskContext, workTask } from "./views/work";
import { answerLease, controlLease, taskLease } from "./views/dispatch";



/**
 * Work (ADR 0156): Tasks may belong to no Project. Lists take an optional
 * Project filter ("" = all, "none" = without a Project); everything else is
 * addressed by the Task id alone.
 */
export const workApi = {
  task: (taskId: string, signal?: AbortSignal): Promise<ProjectTask> => workTask(operationReader(), taskId, signal),
  column: (status: string, project: string, query: string, cursor: string, signal?: AbortSignal): Promise<TaskBoardColumnPage> =>
    taskBoardColumnPage(operationReader(), { status, project, q: query, cursor, limit: 20 }, signal),
  dag: (taskId: string, signal?: AbortSignal): Promise<TaskDagPage> => readTaskDag(operationReader(), taskId, signal),
  /** `project` only matters for `create`; null creates a Task without a Project. */
  mutate: (request: TaskMutationRequest, project?: string | null): Promise<unknown> => mutateWorkTask(operationReader(), request, project),
  /** The Task's current hold, earlier attempts and progress timeline. */
  lease: (taskId: string, signal?: AbortSignal) => taskLease(operationReader(), taskId, signal),
  controlLease: (taskId: string, action: LeaseControlAction, note = "", expectedControlRevision?: number) =>
    controlLease(operationReader(), taskId, action, { note, ...(expectedControlRevision === undefined ? {} : { expectedControlRevision }) }),
  answerLease: (taskId: string, answer: string, questionId?: string) => answerLease(operationReader(), taskId, answer, questionId),
  context: (taskId: string, signal?: AbortSignal) => taskContext<TaskContextView>(operationReader(), taskId, signal),
  inputs: (taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskInputsView>(`/v1/work/inputs?task_id=${encodeURIComponent(taskId)}`, signal),
  inputCandidates: (taskId: string, query: string, signal?: AbortSignal) =>
    apiClient.get<{ documents: { candidates: TaskInputCandidate[]; truncated: boolean };
      methods: { candidates: TaskInputCandidate[]; truncated: boolean } }>(
      `/v1/work/input-candidates?task_id=${encodeURIComponent(taskId)}&query=${encodeURIComponent(query)}`, signal),
  setInputs: (task: ProjectTask, bindings: readonly TaskInputBinding[]) =>
    apiClient.request<{ ok: boolean }>("/v1/work/context-bindings", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ task_id: task.id, bindings, expected_revision: task.revision }),
    }),
  prepare: (task: ProjectTask, acceptance: string[], brief: string) =>
    apiClient.request<{ ok: boolean }>("/v1/work/tasks/prepare", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ task_id: task.id, acceptance, brief, expected_revision: task.revision }),
    }),
  controlAffair: (task: ProjectTask, action: "pause" | "resume" | "stop") =>
    apiClient.request<{ ok: boolean; controls: readonly { task_id: string; recorded: boolean; error?: string }[] }>("/v1/work/lease/control", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ task_id: task.id, action, scope: "affair", expected_revision: task.revision }),
    }),
  /** 换到当前版本: move one Task to its members' current versions (dispatch said upgrade_required). */
  upgradeProfiles: (taskId: string, expectedRevision: string) => apiClient.request<{ ok: boolean; profiles?: { status: string }[] }>("/v1/work/tasks/upgrade-profiles", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ task_id: taskId, expected_revision: expectedRevision }),
  }),
  /** 补充说明: append one comment to a Task, held or not. */
  addComment: (taskId: string, body: string) => apiClient.request<{ ok: boolean; comment_id: string }>("/v1/work/comments", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ task_id: taskId, body: String(body).slice(0, 100_000) }),
  }),
  /** The Task's comments, oldest first, for its progress timeline. */
  comments: (taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskCommentPage>(`/v1/work/comments?task_id=${encodeURIComponent(taskId)}`, signal),
};
