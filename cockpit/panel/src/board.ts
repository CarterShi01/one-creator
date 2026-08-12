import type { BrainSnapshot } from "../../contract/snapshot.js";
import type { CockpitSnapshot } from "../../contract/cockpit.js";
import type {
  BoardCardDetail,
  BoardActionRequest,
  BoardColumnCard,
  BoardColumn,
  BoardProjection,
  CardGraph,
  CardGraphNode,
  BoardCardStatus,
  CronJobProjection,
} from "../../contract/board.js";
import { BOARD_CARD_STATUS, BOARD_COLUMNS, CRON_STATE } from "../../contract/board.js";

/**
 * The board panel projection, card layer.
 *
 * The private side already handles folding and allowlisting; this layer
 * does not redo that, only two things that belong here: preserving
 * availability semantics (an unreachable source becomes `null`, a confirmed
 * empty graph stays `[]`), and defense in depth — a status value must fall
 * inside the contract's closed set, or it is coerced to `unknown` rather
 * than trusted or guessed.
 *
 * Deliberately not done here: no dependency computation, no layout, no
 * merging into the WorkItem layer. Layout is driven by `depth`; the
 * frontend draws by level itself.
 */

function toStatus(raw: unknown): BoardCardStatus {
  return (BOARD_CARD_STATUS as readonly string[]).includes(String(raw))
    ? (raw as BoardCardStatus)
    : "unknown";
}

function toNode(raw: CardGraphNode): CardGraphNode {
  return {
    id: String(raw.id),
    title: String(raw.title ?? ""),
    assignee: raw.assignee ?? null,
    status: toStatus(raw.status),
    // run_id must pass through unchanged: write actions use it as a run-id
    // guard. Missing means null, never 0 — 0 is a legitimate run id shape,
    // and using it as a sentinel would make the guard misjudge
    run_id: typeof raw.run_id === "number" ? raw.run_id : null,
    lease: toLease(raw.lease),
    depth: Number.isFinite(raw.depth) ? Math.max(0, Math.trunc(raw.depth)) : 0,
  };
}

function toGraph(raw: CardGraph): CardGraph {
  const cards = (raw.cards ?? []).map(toNode);
  const known = new Set(cards.map((card) => card.id));
  return {
    board: String(raw.board ?? ""),
    root_id: String(raw.root_id),
    cards,
    // a dangling edge has slipped through the private side once already;
    // guarded again here — a line drawn to nowhere is far worse than one
    // fewer edge
    links: (raw.links ?? []).filter((link) => known.has(link.parent) && known.has(link.child)),
    truncated: Boolean(raw.truncated),
  };
}

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Record<string, unknown>
    : null;
}

function nullableText(raw: unknown): string | null {
  return typeof raw === "string" ? raw : null;
}

function toLease(raw: unknown): BoardColumnCard["lease"] {
  const source = object(raw);
  if (source == null || typeof source.holder !== "string" || source.holder.length === 0) return null;
  return {
    holder: source.holder,
    expires_in_s: typeof source.expires_in_s === "number" && Number.isFinite(source.expires_in_s)
      ? Math.max(0, Math.trunc(source.expires_in_s))
      : null,
  };
}

/** Construct one body-bearing detail from the dedicated P1 response; unknown fields cannot cross. */
export function buildBoardCardDetail(raw: unknown): BoardCardDetail | null {
  const source = object(raw);
  if (!source || source.error || source.id == null) return null;
  const parents = Array.isArray(source.parents) ? source.parents : [];
  const comments = Array.isArray(source.comments) ? source.comments : [];
  const attachments = Array.isArray(source.attachments) ? source.attachments : [];
  return {
    id: String(source.id),
    title: String(source.title ?? ""),
    assignee: nullableText(source.assignee),
    status: toStatus(source.status),
    run_id: typeof source.run_id === "number" && Number.isInteger(source.run_id)
      ? source.run_id
      : null,
    lease: toLease(source.lease),
    body: nullableText(source.body),
    result: nullableText(source.result),
    parents: parents.flatMap((rawParent) => {
      const parent = object(rawParent);
      return parent?.id == null ? [] : [{
        id: String(parent.id),
        result: nullableText(parent.result),
      }];
    }),
    comments: comments.flatMap((rawComment) => {
      const comment = object(rawComment);
      return comment == null ? [] : [{
        author: String(comment.author ?? "unknown"),
        body: String(comment.body ?? ""),
      }];
    }),
    attachments: attachments.flatMap((rawAttachment) => {
      const attachment = object(rawAttachment);
      if (attachment?.filename == null) return [];
      const size = typeof attachment.size === "number" && Number.isFinite(attachment.size)
        ? Math.max(0, Math.trunc(attachment.size))
        : 0;
      return [{
        filename: String(attachment.filename),
        content_type: String(attachment.content_type ?? "application/octet-stream"),
        size,
      }];
    }),
  };
}

/** A card may be fetched only if it already exists in this principal's scoped graph projection. */
export function boardCardVisible(snapshot: CockpitSnapshot, board: string, cardId: string): boolean {
  return snapshot.board_graphs?.some((graph) =>
    graph.board === board && graph.cards.some((card) => card.id === cardId)) === true;
}

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };
const BOARD_KEY = /^[A-Za-z0-9._~-]{1,128}$/;

function requiredText(raw: unknown, field: string, maxLength: number): Accepted<string> {
  if (typeof raw !== "string") return { ok: false, reason: `${field} 必须是字符串` };
  const value = raw.trim();
  return value && value.length <= maxLength
    ? { ok: true, value }
    : { ok: false, reason: `${field} 长度须为 1-${maxLength}` };
}

/**
 * The run guard on these three actions is optional, matching the private
 * side's own signature — but once given, it must be valid. Treating a
 * garbage value as if it were absent would quietly turn the guard into
 * something bypassable.
 */
function optionalRunId(raw: unknown): Accepted<number | undefined> {
  if (raw === undefined) return { ok: true, value: undefined };
  if (typeof raw !== "number" || !Number.isInteger(raw) || raw < 1) {
    return { ok: false, reason: "expected_run_id 若提供则必须是正整数" };
  }
  return { ok: true, value: raw };
}

/** Public direct-action boundary; unknown keys and missing run guards fail before Brain. */
export function acceptBoardAction(raw: unknown): Accepted<BoardActionRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "看板动作必须是对象" };
  const action = String(source.action ?? "");
  const allowedKeys: Record<string, Set<string>> = {
    "board.comment": new Set(["action", "board", "task_id", "body"]),
    "board.complete": new Set(["action", "board", "task_id", "result", "summary", "expected_run_id"]),
    "board.block": new Set(["action", "board", "task_id", "reason", "expected_run_id"]),
    "board.cancel": new Set(["action", "board", "task_id"]),
    "board.unblock": new Set(["action", "board", "task_id", "reason", "expected_run_id"]),
    "board.reassign": new Set(["action", "board", "task_id", "assignee", "expected_run_id"]),
    // answering a pending item: the cockpit and the CLI both go through the
    // same private-side tool, never a raw agent-run action, which would
    // bypass the single source of truth and let the two surfaces diverge
    "board.respond": new Set(["action", "board", "task_id", "request_id", "option_id", "text"]),
  };
  const keys = allowedKeys[action];
  if (!keys) return { ok: false, reason: "action 不在看板动作闭集" };
  const extra = Object.keys(source).filter((key) => !keys.has(key));
  if (extra.length) return { ok: false, reason: `看板动作含未知字段:${extra.join(",")}` };
  const board = String(source.board ?? "");
  const taskId = String(source.task_id ?? "");
  if (!BOARD_KEY.test(board) || !BOARD_KEY.test(taskId)) {
    return { ok: false, reason: "board/task_id 非法" };
  }
  if (action === "board.comment") {
    const body = requiredText(source.body, "body", 8000);
    return body.ok
      ? { ok: true, value: { action, board, task_id: taskId, body: body.value } }
      : body;
  }
  if (action === "board.cancel") {
    return { ok: true, value: { action, board, task_id: taskId } };
  }
  if (action === "board.respond") {
    const requestId = requiredText(source.request_id, "request_id", 128);
    if (!requestId.ok) return requestId;
    const optionId = source.option_id == null ? "" : String(source.option_id);
    const text = source.text == null ? "" : String(source.text);
    // both empty means nothing was answered — no fallback, no guessing: a
    // guessed option could amount to approving a shell-capable agent to
    // install something, the same discipline enforced on the private side
    if (!optionId && !text.trim()) {
      return { ok: false, reason: "答复要么给 option_id,要么给 text" };
    }
    if (optionId.length > 64 || text.length > 2000) return { ok: false, reason: "答复过长" };
    return {
      ok: true,
      value: {
        action, board, task_id: taskId, request_id: requestId.value,
        ...(optionId ? { option_id: optionId } : {}),
        ...(text.trim() ? { text } : {}),
      },
    };
  }
  // these two actions: the run guard is optional, since a blocked card may
  // never have run; every other field is narrowed individually
  // (card-level priority was removed entirely as of this writing)
  if (action === "board.unblock" || action === "board.reassign") {
    const runId = optionalRunId(source.expected_run_id);
    if (!runId.ok) return runId;
    const guard = runId.value === undefined ? {} : { expected_run_id: runId.value };
    if (action === "board.unblock") {
      const reason = source.reason == null ? undefined : requiredText(source.reason, "reason", 4000);
      if (reason && !reason.ok) return reason;
      return { ok: true, value: {
        action, board, task_id: taskId,
        ...(reason?.ok ? { reason: reason.value } : {}),
        ...guard,
      } };
    }
    const assignee = requiredText(source.assignee, "assignee", 200);
    return assignee.ok
      ? { ok: true, value: { action, board, task_id: taskId, assignee: assignee.value, ...guard } }
      : assignee;
  }
  const expectedRunId = source.expected_run_id;
  if (typeof expectedRunId !== "number" || !Number.isInteger(expectedRunId) || expectedRunId < 1) {
    return { ok: false, reason: "expected_run_id 必须是正整数" };
  }
  if (action === "board.block") {
    const reason = requiredText(source.reason, "reason", 4000);
    return reason.ok
      ? { ok: true, value: {
          action, board, task_id: taskId, reason: reason.value, expected_run_id: expectedRunId,
        } }
      : reason;
  }
  if (action !== "board.complete") return { ok: false, reason: "action 不在看板动作闭集" };
  const result = requiredText(source.result, "result", 16000);
  if (!result.ok) return result;
  const summary = source.summary == null ? undefined : requiredText(source.summary, "summary", 2000);
  if (summary && !summary.ok) return summary;
  return { ok: true, value: {
    action,
    board,
    task_id: taskId,
    result: result.value,
    ...(summary?.ok ? { summary: summary.value } : {}),
    expected_run_id: expectedRunId,
  } };
}

export function boardActionToolCall(request: BoardActionRequest, actor = "cockpit"): {
  tool: string;
  args: Record<string, unknown>;
} {
  const { action, ...args } = request;
  // answering a pending item is not a kanban primitive — it dispatches
  // resumption by source (warm/cold), which is the private side's job, so
  // it maps to the same tool the CLI uses
  if (action === "board.respond") return { tool: "work_respond", args };
  return {
    tool: `kanban_${action.slice("board.".length)}`,
    args: action === "board.comment" ? { ...args, author: actor } : args,
  };
}

/**
 * `undefined` (the source is unreachable on the private side) becomes
 * `null`, rendered as a source failure. `[]` (checked, genuinely no graphs)
 * stays `[]`, rendered as an empty state. The two must never be conflated.
 */
export function buildBoardGraphs(snap: BrainSnapshot): CardGraph[] | null {
  if (snap.board_graphs == null) return null;
  return snap.board_graphs.map(toGraph);
}

/**
 * Scoping for a non-founder: keeps only graphs for boards they can see.
 *
 * The same method as run scoping — the criterion is board ownership, not
 * whether a graph carries sensitive fields, since a graph is already
 * metadata-only. When the source is unreachable, `null` passes through as
 * `null`, never coerced to `[]`, which would misreport "cannot see" as "there is none."
 */
export function sanitizeBoardGraphs(
  graphs: CardGraph[] | null,
  boards: Set<string>,
): CardGraph[] | null {
  return graphs?.filter((graph) => boards.has(graph.board)) ?? graphs;
}

// the six-column board — the private side already handles folding and
// allowlisting; this layer only does two things: preserving availability
// semantics (undefined becomes null, [] stays [] ), and defense in depth —
// an out-of-range status/column name is always coerced, never trusted or guessed

function toBoardCard(raw: BoardColumnCard): BoardColumnCard {
  return {
    id: String(raw.id),
    title: String(raw.title ?? ""),
    assignee: raw.assignee ?? null,
    status: (BOARD_CARD_STATUS as readonly string[]).includes(String(raw.status))
      ? raw.status
      : "unknown",
    // run_id passes through unchanged: write actions use it as a run-id
    // guard. Missing is null, never 0 — 0 is a legitimate run id shape and
    // would make the guard misjudge that a run exists
    run_id: typeof raw.run_id === "number" ? raw.run_id : null,
    lease: toLease(raw.lease),
  };
}

function toBoard(raw: BoardProjection): BoardProjection {
  const columns = {} as Record<BoardColumn, BoardColumnCard[]>;
  const truncated = {} as Record<BoardColumn, boolean>;
  for (const name of BOARD_COLUMNS) {
    columns[name] = (raw.columns?.[name] ?? []).map(toBoardCard);
    // absent defaults to truncated: failing to report "there is more"
    // would let a person decide from an incomplete board, while a false
    // positive is only an extra hint — the two errors are not symmetric in
    // cost, so the cheaper one is chosen
    truncated[name] = raw.truncated?.[name] !== false;
  }
  return {
    board: String(raw.board ?? ""),
    cursor: Number.isFinite(raw.cursor) ? raw.cursor : 0,
    columns,
    truncated,
    recent_events: (raw.recent_events ?? []).slice(0, 50),
  };
}

/** `undefined` (source unreachable) becomes `null`; `[]` (checked,
 genuinely no boards) stays `[]`. The two must never be conflated. */
export function buildBoards(snap: BrainSnapshot): BoardProjection[] | null {
  if (snap.boards_detail == null) return null;
  return snap.boards_detail.map(toBoard);
}

/** Scoping for a non-founder: keeps only visible boards. An unreachable
 source passes through as null, never misreported as "there is none." */
export function sanitizeBoards(
  boards: BoardProjection[] | null,
  visible: Set<string>,
): BoardProjection[] | null {
  return boards?.filter((board) => visible.has(board.board)) ?? boards;
}

// scheduled jobs, read-only — the private side's constructive allowlist
// already excludes prompt/script bodies; this layer does not backfill or
// paper over that. If a body field ever leaked through upstream, that
// should fail the private side's own gate, not be silently scrubbed here

export function buildCronJobs(snap: BrainSnapshot): CronJobProjection[] | null {
  if (snap.cron == null) return null;
  return snap.cron.map((job) => ({
    ...job,
    state: (CRON_STATE as readonly string[]).includes(String(job.state)) ? job.state : "unknown",
    skills: Array.isArray(job.skills) ? job.skills.slice(0, 32) : [],
  }));
}

/**
 * A non-founder should not see scheduled jobs at all: they expose the
 * private side's own automation cadence and capacity planning — which jobs
 * run, for whom, on which model. This has nothing to do with project scope
 * and has no partial-visibility cut, so it is a wholesale fail-closed
 * rejection rather than per-item filtering.
 */
export function sanitizeCronJobs(): CronJobProjection[] | null {
  return null;
}
