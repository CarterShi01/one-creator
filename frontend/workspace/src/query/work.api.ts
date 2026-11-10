import type { ProjectTask, TaskBoardColumnPage, TaskContextView, TaskDagPage, TaskMutationRequest } from "@oc/contract/task";
import type { LeaseControlAction } from "@oc/contract/work-dispatch";
import { ocReader } from "./views/client";
import { mutateWorkTask, readTaskDag, taskBoardColumnPage, taskContext, workTask } from "./views/work";
import { answerLease, controlLease, taskLease } from "./views/dispatch";

const reader = ocReader;

/**
 * Work (ADR 0156): Tasks may belong to no Project. Lists take an optional
 * Project filter ("" = all, "none" = without a Project); everything else is
 * addressed by the Task id alone.
 */
export const workApi = {
  task: (taskId: string, signal?: AbortSignal): Promise<ProjectTask> => workTask(reader, taskId, signal),
  column: (status: string, project: string, query: string, cursor: string, signal?: AbortSignal): Promise<TaskBoardColumnPage> =>
    taskBoardColumnPage(reader, { status, project, q: query, cursor, limit: 20 }, signal),
  dag: (taskId: string, signal?: AbortSignal): Promise<TaskDagPage> => readTaskDag(reader, taskId, signal),
  /** `project` only matters for `create`; null creates a Task without a Project. */
  mutate: (request: TaskMutationRequest, project?: string | null): Promise<unknown> => mutateWorkTask(reader, request, project),
  /** The Task's current hold, earlier attempts and progress timeline. */
  lease: (taskId: string, signal?: AbortSignal) => taskLease(reader, taskId, signal),
  controlLease: (taskId: string, action: LeaseControlAction, note = "", expectedControlRevision?: number) =>
    controlLease(reader, taskId, action, { note, ...(expectedControlRevision === undefined ? {} : { expectedControlRevision }) }),
  answerLease: (taskId: string, answer: string, questionId?: string) => answerLease(reader, taskId, answer, questionId),
  context: (taskId: string, signal?: AbortSignal) => taskContext<TaskContextView>(reader, taskId, signal),
};
