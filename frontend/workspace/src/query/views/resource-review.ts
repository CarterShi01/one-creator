/**
 * Review: changes waiting for the person to decide, one list for the four
 * resources (design 第六节).
 *
 * The list is not a third "waiting for me" read. Kinds that reach
 * `GET /v1/attention` (沉淀, 任务提问, 确认结果) are taken from that same
 * response; the two kinds attention does not carry yet read their own list
 * (归档方案 from the reconciliation runs, 团队草案 from `/v1/team/drafts`).
 * Each card keeps the existing decide route of its kind.
 */
import type { ReconciliationRun } from "@oc/contract/agent-knowledge";
import type { HubMessage } from "@oc/contract/automation";
import type { TeamResourceDraft } from "@oc/contract/cockpit";
import type { ActionTarget } from "./agent-actions";
import type { ResourceModule } from "./resource-actions";

export type ReviewKind = "promotion" | "plan" | "draft" | "question" | "confirm";

/** One selected object a card belongs to, in ribbon target terms. */
export interface ReviewObject {
  readonly kind: ActionTarget["kind"];
  readonly id: string;
}

interface ReviewBase {
  /** Unique across kinds. */
  readonly key: string;
  readonly module: ResourceModule;
  readonly objects: readonly ReviewObject[];
  /** Plain Chinese sentence for the card body. */
  readonly text: string;
  /** ISO time the item started waiting. */
  readonly at: string;
}

/** 沉淀: a task result proposed as project material (`POST /v1/project-knowledge/decision`). */
export interface PromotionReview extends ReviewBase {
  readonly kind: "promotion";
  readonly project: string;
  readonly promotionId: string;
}
/** 归档方案: an Agent's plan to file sessions (`POST /v1/reconciliation/decision`). */
export interface PlanReview extends ReviewBase {
  readonly kind: "plan";
  readonly runRef: string;
  readonly planDigest: string;
  readonly allowed: readonly string[];
}
/** 团队草案: a new member or a member change (`POST /v1/team/draft-decision`). */
export interface DraftReview extends ReviewBase {
  readonly kind: "draft";
  readonly draftId: string;
  readonly title: string;
  /** What 看改动 shows: the effect and the touched entries. */
  readonly lines: readonly string[];
}
/** 提问: an Agent holding a task waits for an answer (`POST /v1/work/lease/answer`). */
export interface QuestionReview extends ReviewBase {
  readonly kind: "question";
  readonly taskId: string;
}
/** 确认结果: the router proposed work and waits for the person (`POST /v1/automation/work/confirm`). */
export interface ConfirmReview extends ReviewBase {
  readonly kind: "confirm";
  readonly decisionId: string;
  readonly taskId: string;
}

export type ReviewItem = PromotionReview | PlanReview | DraftReview | QuestionReview | ConfirmReview;

/** The small label on top of a card. */
export const REVIEW_KIND_LABELS: Readonly<Record<ReviewKind, string>> = {
  promotion: "沉淀", plan: "归档方案", draft: "团队草案", question: "提问", confirm: "确认结果",
};

const TASK_PREFIX = "work://task/";

function subjects(item: HubMessage): readonly string[] {
  return item.message.subject_refs ?? [];
}
function suffix(refs: readonly string[], prefix: string): string {
  return refs.find((ref) => ref.startsWith(prefix))?.slice(prefix.length).split("/")[0] ?? "";
}
function objectsOf(refs: readonly string[]): ReviewObject[] {
  const found: ReviewObject[] = [];
  for (const ref of refs) {
    if (ref.startsWith("project://")) found.push({ kind: "project", id: ref.slice("project://".length).split("/")[0]! });
    else if (ref.startsWith(TASK_PREFIX)) found.push({ kind: "task", id: ref.slice(TASK_PREFIX.length) });
  }
  return found.filter((object) => object.id);
}

/**
 * The kinds `/v1/attention` already carries. Other waiting items (blocked
 * tasks, system alerts) are not decisions on a resource and stay in 自动化.
 */
export function reviewFromAttention(items: readonly HubMessage[]): readonly ReviewItem[] {
  const result: ReviewItem[] = [];
  for (const item of items) {
    const refs = subjects(item);
    const at = item.message.occurred_at;
    const type = item.message.message_type;
    if (item.decision?.confirm === "pending" && item.decision.task_ref) {
      const taskId = item.decision.task_ref.startsWith(TASK_PREFIX) ? item.decision.task_ref.slice(TASK_PREFIX.length) : "";
      result.push({
        kind: "confirm", key: `confirm:${item.decision.decision_id}`, module: "work", at,
        objects: [...objectsOf(refs), ...(taskId ? [{ kind: "task" as const, id: taskId }] : [])],
        text: item.decision.note || item.message.summary, decisionId: item.decision.decision_id, taskId,
      });
    } else if (type === "project.knowledge-promotion.pending") {
      const project = suffix(refs, "project://"), promotionId = suffix(refs, "project-knowledge://");
      if (!project || !promotionId) continue;
      result.push({
        kind: "promotion", key: `promotion:${promotionId}`, module: "project", at, objects: objectsOf(refs),
        text: item.message.summary, project, promotionId,
      });
    } else if (type === "work.lease.waiting") {
      const taskId = suffix(refs, TASK_PREFIX);
      if (!taskId) continue;
      result.push({
        kind: "question", key: `question:${item.message.ref}`, module: "work", at, objects: objectsOf(refs),
        text: item.message.summary, taskId,
      });
    }
  }
  return result;
}

/**
 * 归档方案 from today's reconciliation runs. S3 adds the per-Agent session
 * list; S6 swaps the data source here (see {@link reviewFromSessions}) and
 * keeps the card.
 */
export function reviewFromRuns(runs: readonly ReconciliationRun[]): readonly ReviewItem[] {
  return runs.filter((run) => run.state === "awaiting_review" && run.plan_digest).map((run) => {
    const agent = run.selector.kind === "agent" ? run.selector.agent_ref
      : String(run.source_summary.find((row) => typeof row.agent_ref === "string")?.agent_ref ?? "");
    const project = run.target_policy.project_ref ?? "";
    const count = run.plan?.operations.filter((operation) => operation.action !== "skip_evidence").length;
    return {
      kind: "plan" as const, key: `plan:${run.run_ref}`, module: "agent" as const, at: run.updated_at,
      objects: agent ? [{ kind: "agent" as const, id: agent }] : [],
      text: `想把会话整理进${project ? `「${project}」` : "项目"}${count ? `：${count} 处改动` : ""}。`,
      runRef: run.run_ref, planDigest: run.plan_digest!, allowed: run.allowed_decisions,
    };
  });
}

/**
 * Adapter slot for S3's session list (`归档方案` per Agent). Until S6 wires the
 * new route it reads the same runs as {@link reviewFromRuns}.
 */
export const reviewFromSessions = reviewFromRuns;

/** 团队草案 still waiting (`pending`, or `candidate` for a member in training). */
export function reviewFromDrafts(drafts: readonly TeamResourceDraft[]): readonly ReviewItem[] {
  return drafts.filter((draft) => ["pending", "candidate"].includes(draft.status)).map((draft) => {
    const members = new Set<string>();
    for (const value of [draft.role, draft.name, ...(draft.targets ?? []).map((target) => target.object_ref)]) {
      if (value) members.add(value);
    }
    return {
      kind: "draft" as const, key: `draft:${draft.draft_id}`, module: "team" as const, at: draft.created_at ?? "",
      objects: [...members].map((id) => ({ kind: "member" as const, id })),
      text: draft.reason || draft.title, draftId: draft.draft_id, title: draft.title,
      lines: [draft.effect ?? "", ...(draft.targets ?? []).map((target) => target.object_ref ?? target.path ?? "")].filter(Boolean),
    };
  });
}

/**
 * The cards for one page: its resource, and when an object is selected, only
 * the cards about that object. Oldest first, so the longest wait is on top.
 */
export function filterReview(items: readonly ReviewItem[], module: ResourceModule,
                             target?: Pick<ActionTarget, "kind" | "id">): readonly ReviewItem[] {
  return items.filter((item) => item.module === module
    && (!target || item.objects.some((object) => object.kind === target.kind && object.id === target.id)))
    .slice().sort((a, b) => a.at.localeCompare(b.at));
}
