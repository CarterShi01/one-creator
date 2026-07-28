import type { RunProjection } from "../../contract/run.js";
import type { TaskProjection } from "../../contract/task.js";
import { parseRunKey } from "./run-key.js";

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

export function taskForLegacyRun(
  tasks: TaskProjection[] | null,
  key: string,
): TaskProjection | null {
  const target = parseRunKey(key);
  if (tasks == null || target == null) return null;
  const nativeRef = `kanban://${target.board}/${target.cardId}`;
  return tasks.find((task) => task.execution.kind === "backend"
    && task.execution.nativeEvidence.some((item) => item.href === nativeRef)) ?? null;
}