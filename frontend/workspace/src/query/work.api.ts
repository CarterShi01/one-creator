import type { ProjectTask, TaskBoardColumnPage, TaskContextView, TaskDagPage, TaskMutationRequest } from "@oc/contract/task";
import type { LeaseControlAction } from "@oc/contract/work-dispatch";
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
};
