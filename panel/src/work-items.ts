import type { CockpitSnapshot } from "../../contract/cockpit.js";
import {
  WORK_ITEM_HORIZON_VALUES,
  WORK_ITEM_IMPACT_VALUES,
  WORK_ITEM_INTENT_VALUES,
  WORK_ITEM_KIND_VALUES,
  WORK_ITEM_RISK_VALUES,
  WORK_ITEM_SOURCE_VALUES,
  WORK_ITEM_URGENCY_VALUES,
  type WorkItemCreateLabels,
  type WorkItemCreateRequest,
  type WorkItemCreateResponse,
} from "../../contract/work-item.js";

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

const REQUEST_ID = /^wi-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const PROJECT_REF = /^project:\/\/[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;
const GOAL_REF = /^goal:\/\/[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;
const AGENT_REF = /^agent:\/\/[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}(?:#[A-Za-z0-9._~-]{1,64})?$/;
const TAG = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

const REQUEST_KEYS = new Set([
  "request_id", "title", "objective", "project_ref", "goal_refs", "assigned_agent_ref",
  "success_criteria", "constraints", "labels",
]);
const LABEL_KEYS = new Set(["kind", "intent", "source", "impact", "urgency", "risk", "horizon", "tags"]);

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw) ? raw as Record<string, unknown> : null;
}

function text(raw: unknown, field: string, max: number): Accepted<string> {
  if (typeof raw !== "string") return { ok: false, reason: `${field} 必须是字符串` };
  const value = raw.trim();
  if (!value || value.length > max) return { ok: false, reason: `${field} 长度须为 1-${max}` };
  return { ok: true, value };
}

function texts(raw: unknown, field: string, min: number, max: number): Accepted<string[]> {
  if (!Array.isArray(raw) || raw.length < min || raw.length > 64) {
    return { ok: false, reason: `${field} 须为 ${min}-64 项数组` };
  }
  const values: string[] = [];
  for (const item of raw) {
    const checked = text(item, field, max);
    if (!checked.ok) return checked;
    values.push(checked.value);
  }
  return { ok: true, value: values };
}

function enumValue<T extends string>(raw: unknown, field: string, values: readonly T[]): Accepted<T> {
  if (typeof raw !== "string" || !values.includes(raw as T)) {
    return { ok: false, reason: `${field} 不在受控值域` };
  }
  return { ok: true, value: raw as T };
}

function labels(raw: unknown): Accepted<WorkItemCreateLabels> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "labels 必须是对象" };
  const extra = Object.keys(source).filter((key) => !LABEL_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `labels 含未知维度:${extra.join(",")}` };

  const kind = enumValue(source.kind, "labels.kind", WORK_ITEM_KIND_VALUES);
  const intent = enumValue(source.intent, "labels.intent", WORK_ITEM_INTENT_VALUES);
  const origin = enumValue(source.source, "labels.source", WORK_ITEM_SOURCE_VALUES);
  const impact = enumValue(source.impact, "labels.impact", WORK_ITEM_IMPACT_VALUES);
  const urgency = enumValue(source.urgency, "labels.urgency", WORK_ITEM_URGENCY_VALUES);
  const risk = enumValue(source.risk, "labels.risk", WORK_ITEM_RISK_VALUES);
  const horizon = enumValue(source.horizon, "labels.horizon", WORK_ITEM_HORIZON_VALUES);
  if (!kind.ok) return kind;
  if (!intent.ok) return intent;
  if (!origin.ok) return origin;
  if (!impact.ok) return impact;
  if (!urgency.ok) return urgency;
  if (!risk.ok) return risk;
  if (!horizon.ok) return horizon;

  if (!Array.isArray(source.tags) || source.tags.length > 32) {
    return { ok: false, reason: "labels.tags 须为最多 32 项数组" };
  }
  const tags = source.tags.map((item) => typeof item === "string" ? item.trim() : "");
  if (tags.some((tag) => !TAG.test(tag)) || new Set(tags).size !== tags.length) {
    return { ok: false, reason: "labels.tags 须为不重复的小写 slug" };
  }
  return { ok: true, value: {
    kind: kind.value,
    intent: intent.value,
    source: origin.value,
    impact: impact.value,
    urgency: urgency.value,
    risk: risk.value,
    horizon: horizon.value,
    tags,
  } };
}

export function acceptWorkItemCreate(snapshot: CockpitSnapshot, raw: unknown): Accepted<WorkItemCreateRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "工作项草案必须是对象" };
  const extra = Object.keys(source).filter((key) => !REQUEST_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `工作项草案含未知字段:${extra.join(",")}` };
  if (typeof source.request_id !== "string" || !REQUEST_ID.test(source.request_id)) {
    return { ok: false, reason: "request_id 不是有效的 WorkItem UUID" };
  }

  const title = text(source.title, "title", 160);
  if (!title.ok) return title;
  const objective = text(source.objective, "objective", 8000);
  if (!objective.ok) return objective;
  const success = texts(source.success_criteria, "success_criteria", 1, 2000);
  if (!success.ok) return success;
  const constraints = texts(source.constraints, "constraints", 0, 2000);
  if (!constraints.ok) return constraints;
  const checkedLabels = labels(source.labels);
  if (!checkedLabels.ok) return checkedLabels;

  const projectRef = typeof source.project_ref === "string" ? source.project_ref : "";
  const projectSlug = PROJECT_REF.exec(projectRef)?.[0]?.slice("project://".length);
  const projects = new Set(snapshot.projects.flatMap((group) => group.projects.map((project) => project.slug)));
  if (!projectSlug || !projects.has(projectSlug)) return { ok: false, reason: "project_ref 不在当前项目权威中" };

  const assignedAgentRef = typeof source.assigned_agent_ref === "string" ? source.assigned_agent_ref : "";
  if (!AGENT_REF.test(assignedAgentRef)) return { ok: false, reason: "assigned_agent_ref 非法" };
  const agents = new Set((snapshot.team.portal?.roster ?? []).map((role) => `agent://${role.name}`));
  if (!agents.has(assignedAgentRef)) return { ok: false, reason: "assigned_agent_ref 不在当前 Team 权威中" };

  if (!Array.isArray(source.goal_refs) || source.goal_refs.length > 64) {
    return { ok: false, reason: "goal_refs 须为最多 64 项数组" };
  }
  const goalRefs = source.goal_refs.map(String);
  const knownGoals = new Set(snapshot.goals.map((goal) => `goal://${goal.slug}`));
  if (new Set(goalRefs).size !== goalRefs.length
    || goalRefs.some((ref) => !GOAL_REF.test(ref) || !knownGoals.has(ref))) {
    return { ok: false, reason: "goal_refs 含重复或未知 Goal" };
  }

  return { ok: true, value: {
    request_id: source.request_id,
    title: title.value,
    objective: objective.value,
    project_ref: projectRef,
    goal_refs: goalRefs,
    assigned_agent_ref: assignedAgentRef,
    success_criteria: success.value,
    constraints: constraints.value,
    labels: checkedLabels.value,
  } };
}

export function workItemToolCall(draft: WorkItemCreateRequest): { tool: "task_send"; args: Record<string, unknown> } {
  return {
    tool: "task_send",
    args: {
      message: {
        messageId: draft.request_id,
        role: "ROLE_USER",
        parts: [{ text: draft.objective }],
      },
      request_extension: {
        tracking: "required",
        executionMode: "delegated",
        targetAgentRef: draft.assigned_agent_ref,
      },
      task_extension: {
        schemaVersion: 1,
        title: draft.title,
        objective: draft.objective,
        labels: draft.labels,
        projectRef: draft.project_ref,
        goalRefs: draft.goal_refs,
        successCriteria: draft.success_criteria,
        constraints: draft.constraints,
        createdByRef: "principal://founder",
        assignedAgentRef: draft.assigned_agent_ref,
        coordinatorRef: null,
        dependencyTaskRefs: [],
        execution: { mode: "delegated", backendRef: null, nativeRefs: [] },
      },
    },
  };
}

export function workItemResult(raw: unknown): Accepted<WorkItemCreateResponse> {
  const source = object(raw);
  const task = object(source?.task);
  if (source?.ok !== true || typeof task?.id !== "string") {
    const error = object(source?.error);
    return { ok: false, reason: typeof error?.message === "string" ? error.message : "Brain 未返回已创建的工作项" };
  }
  const status = object(task.status);
  return { ok: true, value: {
    id: task.id,
    state: typeof status?.state === "string" ? status.state : "TASK_STATE_SUBMITTED",
  } };
}
