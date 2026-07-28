import type { RunProjection } from "../../contract/run.js";
import type { TaskProjection } from "../../contract/task.js";

export type WorkSource =
  | { kind: "tasks"; tasks: TaskProjection[] }
  | { kind: "runs"; runs: RunProjection[] | null };

/** Task key presence wins even when the authoritative Task list is empty. */
export function selectWorkSource(
  tasks: TaskProjection[] | null,
  runs: RunProjection[] | null,
): WorkSource {
  return tasks === null ? { kind: "runs", runs } : { kind: "tasks", tasks };
}