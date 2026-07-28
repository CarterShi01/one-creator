import type { TaskProjection } from "../../contract/task";

/** Task IDs are opaque and remain unparsed across Web deep links. */
export function taskKey(task: TaskProjection): string {
  return task.id;
}