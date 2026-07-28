import type { Ref } from "../../contract/cockpit.js";
import type { BrainSnapshot, BrainTaskRecord } from "../../contract/snapshot.js";
import { OC_TASK_EXTENSION_URI } from "../../contract/snapshot.js";
import {
  A2A_TASK_STATES,
  type A2ATaskState,
  type TaskExecutionProjection,
  type TaskHolder,
  type TaskNextAction,
  type TaskProjection,
  type TaskSubstate,
} from "../../contract/task.js";

const TASK_STATES = new Set<string>(A2A_TASK_STATES);
const SUBSTATES = new Set<TaskSubstate>([
  "queued", "waiting-dependency", "dependency-failed", "stalled", "waiting-agent",
  "waiting-backend", "waiting-external", "unknown",
]);

function ref(raw: string, label?: string): Ref {
  const tail = raw.split("://", 2)[1] ?? raw;
  return { label: label ?? tail, href: raw };
}

function refs(values: string[] | undefined): Ref[] | null {
  return values == null ? null : values.map((value) => ref(value));
}

function holderOf(raw: BrainTaskRecord): TaskHolder {
  const kind = raw.status.metadata?.[OC_TASK_EXTENSION_URI]?.holder?.kind;
  if (kind === "principal") return "human";
  if (kind === "agent" || kind === "external" || kind === "none" || kind === "unknown") return kind;
  return "unknown";
}

function nextActionOf(raw: BrainTaskRecord): TaskNextAction | undefined {
  const action = raw.status.metadata?.[OC_TASK_EXTENSION_URI]?.nextAction;
  if (!action?.label || !action.guide) return undefined;
  const actor = action.actor === "founder"
    ? "human"
    : action.actor === "agent" || action.actor === "external"
      ? action.actor
      : null;
  if (actor == null) return undefined;
  return {
    actor,
    label: action.label,
    guide: action.guide,
    ...(action.surfaceRef ? { surface: ref(action.surfaceRef) } : {}),
  };
}

function executionOf(raw: BrainTaskRecord): TaskExecutionProjection {
  const execution = raw.metadata[OC_TASK_EXTENSION_URI]?.execution;
  if (execution == null) return { kind: "unknown" };
  if (execution.backendRef == null) return { kind: "direct" };
  return {
    kind: "backend",
    backend: ref(execution.backendRef),
    ...(execution.surfaceRef ? { surface: ref(execution.surfaceRef) } : {}),
    nativeEvidence: (execution.nativeRefs ?? []).map((value) => ref(value)),
  };
}

function artifactRefs(raw: BrainTaskRecord): Ref[] | null {
  if (raw.artifacts == null) return null;
  return raw.artifacts.flatMap((artifact) =>
    artifact.refs.map((value) => ref(value, artifact.name || artifact.artifactId)));
}

export function taskProjectRef(raw: BrainTaskRecord): string | null {
  return raw.metadata[OC_TASK_EXTENSION_URI]?.projectRef ?? null;
}

export function buildTask(raw: BrainTaskRecord): TaskProjection {
  const metadata = raw.metadata[OC_TASK_EXTENSION_URI] ?? {};
  const dynamic = raw.status.metadata?.[OC_TASK_EXTENSION_URI];
  const state = TASK_STATES.has(raw.status.state)
    ? raw.status.state as A2ATaskState
    : "TASK_STATE_UNSPECIFIED";
  const substate = SUBSTATES.has(dynamic?.substate as TaskSubstate)
    ? dynamic?.substate as TaskSubstate
    : undefined;
  const nextAction = nextActionOf(raw);

  return {
    id: raw.id,
    context_id: raw.contextId ?? null,
    title: metadata.title || "未命名工作项",
    ...(metadata.objective ? { objective: metadata.objective } : {}),
    ...(metadata.labels ? { labels: metadata.labels } : {}),
    project: ref(metadata.projectRef ?? "project://unknown"),
    goals: refs(metadata.goalRefs),
    state,
    ...(substate ? { substate } : {}),
    holder: holderOf(raw),
    assigned_agent: metadata.assignedAgentRef
      ? { state: "known", ref: ref(metadata.assignedAgentRef) }
      : { state: "unknown" },
    coordinator: metadata.coordinatorRef === null
      ? { state: "none" }
      : metadata.coordinatorRef
        ? { state: "known", ref: ref(metadata.coordinatorRef) }
        : { state: "unknown" },
    success: metadata.successCriteria ?? null,
    constraints: metadata.constraints ?? null,
    ...(nextAction ? { next_action: nextAction } : {}),
    artifacts: artifactRefs(raw),
    ...(raw.attempt ? {
      attempt: {
        id: raw.attempt.id,
        executor: ref(raw.attempt.executorRef),
        ...(raw.attempt.handRef ? { hand: ref(raw.attempt.handRef) } : {}),
        state: raw.attempt.state,
        started_at: raw.attempt.startedAt ?? null,
        heartbeat_at: raw.attempt.heartbeatAt ?? null,
        ended_at: raw.attempt.endedAt ?? null,
        ...(raw.attempt.outcome ? { outcome: raw.attempt.outcome } : {}),
      },
    } : {}),
    evidence: raw.evidenceRefs.map((value) => ref(value)),
    updated_at: raw.updatedAt ?? raw.status.timestamp ?? null,
    execution: executionOf(raw),
    legacy: raw.legacy,
  };
}

export function buildTasks(snap: BrainSnapshot): TaskProjection[] | null {
  if (snap.tasks == null) return null;
  return snap.tasks.map(buildTask);
}