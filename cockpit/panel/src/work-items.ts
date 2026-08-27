import type { CreateOptions } from "../../contract/experience.js";
import type { Ref } from "../../contract/cockpit.js";
import type { AuthorityReadSet, WorkItemSourceRecord } from "../../contract/authority-read.js";
import {
  WORK_ITEM_BUSINESS_STATUS,
  WORK_ITEM_EXCEPTION_KIND,
  WORK_ITEM_EXECUTION_STATE,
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
  type WorkItemAcceptRequest,
  type WorkItemAcknowledgeRequest,
  type WorkItemCancelRequest,
  type WorkItemRevisionRequest,
  type WorkItemUpdateRequest,
  type WorkItemException,
  type WorkItemProjection,
} from "../../contract/work-item.js";

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

export type WorkItemControlOperation = "update" | "accept" | "cancel" | "request-revision" | "ledger/acknowledge";
export type WorkItemControlRequest = WorkItemUpdateRequest | WorkItemAcceptRequest
  | WorkItemCancelRequest | WorkItemRevisionRequest | WorkItemAcknowledgeRequest;
type WorkItemCreateCatalog = Pick<CreateOptions, "projects" | "goals" | "team" | "infra">;
type WorkItemControlCatalog = Pick<CreateOptions, "goals"> & { workitems: WorkItemProjection[] | null };

const REQUEST_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const PROJECT_REF = /^project:\/\/[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;
const GOAL_REF = /^goal:\/\/[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;
const AGENT_REF = /^agent:\/\/[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}(?:#[A-Za-z0-9._~-]{1,64})?$/;
const HAND_REF = /^hand:\/\/[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$/;
const WORKFLOW_REF = /^workflow:\/\/[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$/;
const TAG = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

const REQUEST_KEYS = new Set([
  "request_id", "title", "objective", "project_ref", "goal_refs",
  "success_criteria", "constraints", "labels", "execution_policy",
]);
const LABEL_KEYS = new Set(["kind", "intent", "source", "impact", "urgency", "risk", "horizon", "tags"]);
const POLICY_KEYS = new Set([
  "coordinator_role_ref", "required_role_refs", "allowed_role_refs",
  "preferred_hand_refs", "allowed_hand_refs", "workflow_ref",
]);

function ref(raw: string): Ref {
  return { label: raw.split("://", 2)[1] ?? raw, href: raw };
}

/** Extracts the project/unit path from a board reference; anything else
 is null — never guessed, no compatibility with older board addressing. */
function boardSlug(raw: string | null | undefined): string | null {
  if (typeof raw !== "string" || !raw.startsWith("kanban://")) return null;
  const slug = raw.slice("kanban://".length);
  const parts = slug.split("/");
  return parts.length === 2 && parts.every(Boolean) ? slug : null;
}

function refs(values: string[] | null | undefined): Ref[] | null {
  return values == null ? null : values.map(ref);
}

function optionalRef(value: string | null | undefined, label?: string): Ref | null {
  return value ? { ...ref(value), ...(label ? { label } : {}) } : null;
}

function validState<T extends string>(value: string, allowed: readonly T[], fallback: T): T {
  return allowed.includes(value as T) ? value as T : fallback;
}

function exception(raw: WorkItemSourceRecord["exceptions"][number]): WorkItemException | null {
  if (!(WORK_ITEM_EXCEPTION_KIND as readonly string[]).includes(raw.kind)) return null;
  return { kind: raw.kind, count: Math.max(1, Math.trunc(raw.count)), summary: String(raw.summary ?? "") };
}

export function buildWorkItem(raw: WorkItemSourceRecord): WorkItemProjection {
  const stableRef = raw.ref || `${raw.project_ref.replace(/^project:/, "workitem:")}/${raw.id}`;
  return {
    id: String(raw.id),
    ref: stableRef,
    revision: typeof raw.revision === "number" && raw.revision >= 1 ? raw.revision : null,
    project: ref(raw.project_ref),
    title: String(raw.title || "未命名工作项"),
    objective: String(raw.objective || ""),
    goals: refs(raw.goal_refs),
    success: raw.success_criteria ?? null,
    constraints: raw.constraints ?? null,
    labels: raw.labels,
    business_status: validState(raw.business_status, WORK_ITEM_BUSINESS_STATUS, "active"),
    execution_state: validState(raw.execution_state, WORK_ITEM_EXECUTION_STATE, "unknown"),
    execution_summary: {
      total: raw.execution_summary?.total ?? null,
      done: raw.execution_summary?.done ?? null,
      running: raw.execution_summary?.running ?? null,
      blocked: raw.execution_summary?.blocked ?? null,
      ready: raw.execution_summary?.ready ?? null,
      complete: raw.execution_summary?.complete === true,
    },
    current_roles: refs(raw.current_role_refs),
    current_hands: refs(raw.current_hand_refs),
    exceptions: (raw.exceptions ?? []).map(exception).filter((item): item is WorkItemException => item !== null),
    work_unit: optionalRef(raw.work_unit_ref, "Work Unit"),
    artifact_index: optionalRef(raw.artifact_index_ref, "Artifact Index"),
    ledger: (raw.ledger ?? []).map((entry) => ({
      ref: String(entry.ref),
      verdict: entry.verdict,
      one_line: String(entry.one_line),
      evidence_ref: entry.evidence_ref ?? null,
      card_ref: entry.card_ref ?? null,
      acked: entry.acked === true,
      at: String(entry.at),
    })),
    coordinator_role: optionalRef(raw.coordinator_role_ref),
    required_roles: refs(raw.required_role_refs),
    allowed_roles: refs(raw.allowed_role_refs),
    preferred_hands: refs(raw.preferred_hand_refs),
    allowed_hands: refs(raw.allowed_hand_refs),
    workflow: optionalRef(raw.workflow_ref),
    root_card: optionalRef(raw.root_card_ref),
    // extracts the project/unit path; a mismatched shape is treated as
    // absent — the board name is used for equality matching, and guessing
    // a partial one would silently fail to match, harder to debug than null
    board: boardSlug(raw.board_ref),
    execution_surface: optionalRef(raw.execution_surface_ref),
    created_by: optionalRef(raw.created_by_ref),
    created_at: raw.created_at ?? null,
    updated_at: raw.updated_at ?? null,
  };
}

export function buildWorkItems(snap: AuthorityReadSet): WorkItemProjection[] | null {
  if (snap.workitems == null) return null;
  return snap.workitems.map(buildWorkItem);
}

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

function refList(raw: unknown, field: string, pattern: RegExp, known: Set<string>): Accepted<string[]> {
  if (!Array.isArray(raw) || raw.length > 128) return { ok: false, reason: `${field} 须为最多 128 项数组` };
  const values = raw.map(String);
  if (new Set(values).size !== values.length || values.some((value) => !pattern.test(value) || !known.has(value))) {
    return { ok: false, reason: `${field} 含重复、非法或未知引用` };
  }
  return { ok: true, value: values };
}

export function acceptWorkItemCreate(snapshot: WorkItemCreateCatalog, raw: unknown): Accepted<WorkItemCreateRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "工作项草案必须是对象" };
  const extra = Object.keys(source).filter((key) => !REQUEST_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `工作项草案含未知字段:${extra.join(",")}` };
  if (typeof source.request_id !== "string" || !REQUEST_ID.test(source.request_id)) {
    return { ok: false, reason: "request_id 不是有效 UUID" };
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

  if (!Array.isArray(source.goal_refs) || source.goal_refs.length > 64) {
    return { ok: false, reason: "goal_refs 须为最多 64 项数组" };
  }
  const goalRefs = source.goal_refs.map(String);
  const knownGoals = new Set(snapshot.goals.map((goal) => `goal://${goal.slug}`));
  if (new Set(goalRefs).size !== goalRefs.length
    || goalRefs.some((ref) => !GOAL_REF.test(ref) || !knownGoals.has(ref))) {
    return { ok: false, reason: "goal_refs 含重复或未知 Goal" };
  }

  const policy = object(source.execution_policy);
  if (!policy) return { ok: false, reason: "execution_policy 必须是对象" };
  const extraPolicy = Object.keys(policy).filter((key) => !POLICY_KEYS.has(key));
  if (extraPolicy.length) return { ok: false, reason: `execution_policy 含未知字段:${extraPolicy.join(",")}` };
  const knownRoles = new Set((snapshot.team.portal?.roster ?? []).map((role) => `agent://${role.name}`));
  const knownHands = new Set(snapshot.infra.flatMap((group) => group.items)
    .map((item) => item.ref).filter((value) => HAND_REF.test(value)));
  const requiredRoles = refList(policy.required_role_refs, "required_role_refs", AGENT_REF, knownRoles);
  const allowedRoles = refList(policy.allowed_role_refs, "allowed_role_refs", AGENT_REF, knownRoles);
  const preferredHands = refList(policy.preferred_hand_refs, "preferred_hand_refs", HAND_REF, knownHands);
  const allowedHands = refList(policy.allowed_hand_refs, "allowed_hand_refs", HAND_REF, knownHands);
  if (!requiredRoles.ok) return requiredRoles;
  if (!allowedRoles.ok) return allowedRoles;
  if (!preferredHands.ok) return preferredHands;
  if (!allowedHands.ok) return allowedHands;
  const coordinator = policy.coordinator_role_ref;
  if (coordinator !== null && (typeof coordinator !== "string" || !AGENT_REF.test(coordinator) || !knownRoles.has(coordinator))) {
    return { ok: false, reason: "coordinator_role_ref 非法或不在当前 Team 权威中" };
  }
  const workflow = policy.workflow_ref;
  if (workflow !== null && (typeof workflow !== "string" || !WORKFLOW_REF.test(workflow))) {
    return { ok: false, reason: "workflow_ref 非法" };
  }
  const allowedRoleSet = new Set(allowedRoles.value);
  if (allowedRoleSet.size && requiredRoles.value.some((value) => !allowedRoleSet.has(value))) {
    return { ok: false, reason: "required_role_refs 必须属于 allowed_role_refs" };
  }
  if (coordinator && allowedRoleSet.size && !allowedRoleSet.has(coordinator)) {
    return { ok: false, reason: "coordinator_role_ref 必须属于 allowed_role_refs" };
  }
  const allowedHandSet = new Set(allowedHands.value);
  if (allowedHandSet.size && preferredHands.value.some((value) => !allowedHandSet.has(value))) {
    return { ok: false, reason: "preferred_hand_refs 必须属于 allowed_hand_refs" };
  }

  return { ok: true, value: {
    request_id: source.request_id,
    title: title.value,
    objective: objective.value,
    project_ref: projectRef,
    goal_refs: goalRefs,
    success_criteria: success.value,
    constraints: constraints.value,
    labels: checkedLabels.value,
    execution_policy: {
      coordinator_role_ref: coordinator as string | null,
      required_role_refs: requiredRoles.value,
      allowed_role_refs: allowedRoles.value,
      preferred_hand_refs: preferredHands.value,
      allowed_hand_refs: allowedHands.value,
      workflow_ref: workflow as string | null,
    },
  } };
}

/**
 * Validate one human WorkItem control against the caller-scoped projection.
 * The stable ref is never accepted from the browser: it is resolved from the
 * visible item so an id cannot be used as an existence oracle across scopes.
 */
export function acceptWorkItemControl(
  snapshot: WorkItemControlCatalog,
  id: string,
  operation: WorkItemControlOperation,
  raw: unknown,
): Accepted<WorkItemControlRequest> {
  const item = snapshot.workitems?.find((candidate) => candidate.id === id);
  if (!item) return { ok: false, reason: "工作项不存在或当前身份不可见" };
  if (item.business_status !== "active") return { ok: false, reason: "已结束的工作项不可修改" };
  if (item.revision == null) return { ok: false, reason: "工作项源未提供 revision，暂不能安全写入" };
  const source = object(raw);
  if (!source) return { ok: false, reason: "工作项动作必须是对象" };
  const expected = source.expected_revision;
  if (!Number.isInteger(expected) || Number(expected) < 1) {
    return { ok: false, reason: "expected_revision 必须是正整数" };
  }
  const workitemRef = item.ref
    ?? `${item.project.href.replace(/^project:/, "workitem:")}/${item.id}`;
  const base: WorkItemCancelRequest = {
    workitem_ref: workitemRef,
    expected_revision: Number(expected),
  };

  if (operation === "cancel") {
    const extra = Object.keys(source).filter((key) => key !== "expected_revision");
    return extra.length
      ? { ok: false, reason: `取消动作含未知字段:${extra.join(",")}` }
      : { ok: true, value: base };
  }

  if (operation === "request-revision") {
    const extra = Object.keys(source).filter((key) => !["expected_revision", "feedback"].includes(key));
    if (extra.length) return { ok: false, reason: `要求修改动作含未知字段:${extra.join(",")}` };
    const feedback = text(source.feedback, "feedback", 600);
    return feedback.ok
      ? { ok: true, value: { ...base, feedback: feedback.value } }
      : feedback;
  }

  if (operation === "accept") {
    const extra = Object.keys(source).filter((key) => !["expected_revision", "artifact_index_ref"].includes(key));
    if (extra.length) return { ok: false, reason: `验收动作含未知字段:${extra.join(",")}` };
    const artifact = source.artifact_index_ref;
    const expectedArtifact = item.work_unit ? `${item.work_unit.href}/artifact-index.yaml` : null;
    if (typeof artifact !== "string" || !expectedArtifact || artifact !== expectedArtifact) {
      return { ok: false, reason: "Artifact Index 必须位于当前 Work Unit 的 artifact-index.yaml" };
    }
    return { ok: true, value: { ...base, artifact_index_ref: artifact } };
  }

  if (operation === "ledger/acknowledge") {
    const extra = Object.keys(source).filter((key) => !["expected_revision", "indexes"].includes(key));
    if (extra.length) return { ok: false, reason: `确认动作含未知字段:${extra.join(",")}` };
    if (!Array.isArray(source.indexes) || source.indexes.length === 0
      || source.indexes.some((index) => !Number.isInteger(index) || Number(index) < 0)
      || new Set(source.indexes.map(Number)).size !== source.indexes.length) {
      return { ok: false, reason: "indexes 必须是不重复的非负整数数组" };
    }
    return { ok: true, value: { ...base, indexes: source.indexes.map(Number) } };
  }

  const allowed = new Set([
    "expected_revision", "title", "objective", "goal_refs", "success_criteria", "constraints",
  ]);
  const extra = Object.keys(source).filter((key) => !allowed.has(key));
  if (extra.length) return { ok: false, reason: `更新动作含未知字段:${extra.join(",")}` };
  const changes: Omit<WorkItemUpdateRequest, "workitem_ref" | "expected_revision"> = {};
  if (source.title !== undefined) {
    const checked = text(source.title, "title", 160);
    if (!checked.ok) return checked;
    changes.title = checked.value;
  }
  if (source.objective !== undefined) {
    const checked = text(source.objective, "objective", 8000);
    if (!checked.ok) return checked;
    changes.objective = checked.value;
  }
  for (const key of ["success_criteria", "constraints"] as const) {
    if (source[key] === undefined) continue;
    const checked = texts(source[key], key, key === "success_criteria" ? 1 : 0, 2000);
    if (!checked.ok) return checked;
    changes[key] = checked.value;
  }
  if (source.goal_refs !== undefined) {
    if (!Array.isArray(source.goal_refs) || source.goal_refs.length > 64) {
      return { ok: false, reason: "goal_refs 须为最多 64 项数组" };
    }
    const values = source.goal_refs.map(String);
    const known = new Set(snapshot.goals.map((goal) => `goal://${goal.slug}`));
    if (new Set(values).size !== values.length || values.some((value) => !GOAL_REF.test(value) || !known.has(value))) {
      return { ok: false, reason: "goal_refs 含重复或未知 Goal" };
    }
    changes.goal_refs = values;
  }
  if (Object.keys(changes).length === 0) return { ok: false, reason: "至少提供一个要更新的字段" };
  return { ok: true, value: { ...base, ...changes } };
}

export function workItemToolCall(
  draft: WorkItemCreateRequest,
): { tool: "workitem_create"; args: Record<string, unknown> } {
  return {
    tool: "workitem_create",
    args: {
      request_id: draft.request_id,
      title: draft.title,
      objective: draft.objective,
      project_ref: draft.project_ref,
      goal_refs: draft.goal_refs,
      success_criteria: draft.success_criteria,
      constraints: draft.constraints,
      labels: draft.labels,
      execution_policy: draft.execution_policy,
    },
  };
}

export function workItemResult(raw: unknown): Accepted<WorkItemCreateResponse> {
  const source = object(raw);
  const workitem = object(source?.workitem);
  if (typeof workitem?.id !== "string") {
    const error = object(source?.error);
    return { ok: false, reason: typeof error?.message === "string" ? error.message : "WorkItem authority 未返回已创建的工作项" };
  }
  return { ok: true, value: {
    id: workitem.id,
    business_status: (WORK_ITEM_BUSINESS_STATUS as readonly unknown[]).includes(workitem.status)
      ? workitem.status as WorkItemCreateResponse["business_status"]
      : "active",
  } };
}
