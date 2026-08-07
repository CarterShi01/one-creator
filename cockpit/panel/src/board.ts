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
 * 看板面投影(Card 层)—— ADR 0083。
 *
 * Brain 侧已经做过归并与白名单(`brain-mcp/kernel/boundary/egress.py::card_graph`),这里**不重做**,
 * 只做两件本层该做的事:
 *   ① 可用性语义保真 —— `undefined`(源不可达)→ `null`,`[]`(确认没有图)原样;
 *   ② 纵深校验 —— 状态值必须落在契约闭集里,越界一律 `unknown`(不信上游,也不猜)。
 *
 * 刻意**不做**的事:不算依赖、不排版、不合并到 WorkItem 层。布局靠 `depth`,前端自己按层画。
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
    // run_id 必须原样透传:写动作靠它做 run-id 守卫(ADR 0010)。
    // 拿不到就是 null,**不是 0** —— 0 是一个真实的 run id 形状,会让守卫误判。
    run_id: typeof raw.run_id === "number" ? raw.run_id : null,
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
    // 悬空边 Brain 已丢过一次;这里再挡一次 —— 画出指向虚空的线比少一条边糟糕得多。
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
 * 放行三动作的 run 守卫是**可选**的(与 Brain 签名一致),但给了就必须合法 ——
 * 「传了个垃圾值 = 当没传」会把守卫悄悄变成可绕过的。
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
    "board.priority": new Set(["action", "board", "task_id", "priority", "expected_run_id"]),
    // 待人项答复(2026-08-06)。座舱与 `/next` 走**同一个** brain 工具 `work_respond` ——
    // 不接 `agent_run_*`:那会绕开唯一真相(Kanban),两个面立刻分叉。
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
    // 两者都空 = 什么都没答。**不兜底、不猜** —— 猜出来的 option 可能等于
    // 批准一个有 shell 的 agent 去装东西(与 brain 侧 `pending.validate_answer` 同一条纪律)。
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
  // ── 放行三动作:run 守卫可选(blocked 卡可能从未跑过),其余字段逐条收窄 ──
  if (action === "board.unblock" || action === "board.reassign" || action === "board.priority") {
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
    if (action === "board.reassign") {
      const assignee = requiredText(source.assignee, "assignee", 200);
      return assignee.ok
        ? { ok: true, value: { action, board, task_id: taskId, assignee: assignee.value, ...guard } }
        : assignee;
    }
    // board.priority —— 范围在这里也判一次(纵深),**拒绝而不夹紧**:
    // 悄悄把 9 改成 5,人会以为设了最高优先级而实际没有。
    const priority = source.priority;
    if (typeof priority !== "number" || !Number.isInteger(priority) || priority < 0 || priority > 5) {
      return { ok: false, reason: "priority 必须是 0-5 的整数(1=最高,5=最低,0=未定级)" };
    }
    return { ok: true, value: { action, board, task_id: taskId, priority, ...guard } };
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
  // 待人项答复不是 kanban 原语 —— 它要按 source 分派恢复(热/冷),那是 brain 的事。
  // 所以它映到 `work_respond`,与手面(`/next`)**同一个**工具。
  if (action === "board.respond") return { tool: "work_respond", args };
  return {
    tool: `kanban_${action.slice("board.".length)}`,
    args: action === "board.comment" ? { ...args, author: actor } : args,
  };
}

/**
 * `undefined` = Brain 侧该源不可达 → `null`(前端渲染源故障)。
 * `[]` = 查过了、一张图都没有 → `[]`(前端渲染空态)。**两者不许混。**
 */
export function buildBoardGraphs(snap: BrainSnapshot): CardGraph[] | null {
  if (snap.board_graphs == null) return null;
  return snap.board_graphs.map(toGraph);
}

/**
 * Partner 裁剪:只留可见 board 的图。
 *
 * 与 runs 同法 —— 判据是 board 归属,不是"图里有没有敏感字段"(图本来就 metadata-only)。
 * 源不可达(`null`)时原样透传 `null`,不要变成 `[]`:那会把"看不了"谎报成"没有"。
 */
export function sanitizeBoardGraphs(
  graphs: CardGraph[] | null,
  boards: Set<string>,
): CardGraph[] | null {
  return graphs?.filter((graph) => boards.has(graph.board)) ?? graphs;
}

// ── 六列看板(ADR 0083 §3.3 修订)────────────────────────────────────────────
// Brain 侧已做过归并与白名单;这里只做本层该做的两件事:
//   ① 可用性语义保真(undefined→null,[] 原样);
//   ② 纵深校验 —— 状态/列名越界一律兜住,不信上游也不猜。

function toBoardCard(raw: BoardColumnCard): BoardColumnCard {
  return {
    id: String(raw.id),
    title: String(raw.title ?? ""),
    assignee: raw.assignee ?? null,
    status: (BOARD_CARD_STATUS as readonly string[]).includes(String(raw.status))
      ? raw.status
      : "unknown",
    priority: raw.priority ?? null,
    // run_id 原样透传:写动作靠它做 run-id 守卫(ADR 0010)。
    // 拿不到是 null,**不是 0** —— 0 是合法的 run id 形状,会让守卫误判成"有 run"。
    run_id: typeof raw.run_id === "number" ? raw.run_id : null,
  };
}

function toBoard(raw: BoardProjection): BoardProjection {
  const columns = {} as Record<BoardColumn, BoardColumnCard[]>;
  const truncated = {} as Record<BoardColumn, boolean>;
  for (const name of BOARD_COLUMNS) {
    columns[name] = (raw.columns?.[name] ?? []).map(toBoardCard);
    // 缺省按**已截断**处理:漏报"还有更多"会让人照着不完整的板做决定,
    // 误报只是多一行提示。两种错的代价不对称,选代价小的那边。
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

/** `undefined` = 源不可达 → `null`;`[]` = 查过了一块板都没有 → `[]`。两者不许混。 */
export function buildBoards(snap: BrainSnapshot): BoardProjection[] | null {
  if (snap.boards_detail == null) return null;
  return snap.boards_detail.map(toBoard);
}

/** Partner 裁剪:只留可见 board。源不可达原样透传 null,不谎报成"没有"。 */
export function sanitizeBoards(
  boards: BoardProjection[] | null,
  visible: Set<string>,
): BoardProjection[] | null {
  return boards?.filter((board) => visible.has(board.board)) ?? boards;
}

// ── 定时任务(只读)────────────────────────────────────────────────────────
// Brain 已把 prompt/script 正文挡在构造式白名单外(ADR 0082 §4)。这里**不做兜底补全** ——
// 如果哪天上游漏出了正文字段,应该是 Brain 的门红,而不是被前端悄悄擦掉。

export function buildCronJobs(snap: BrainSnapshot): CronJobProjection[] | null {
  if (snap.cron == null) return null;
  return snap.cron.map((job) => ({
    ...job,
    state: (CRON_STATE as readonly string[]).includes(String(job.state)) ? job.state : "unknown",
    skills: Array.isArray(job.skills) ? job.skills.slice(0, 32) : [],
  }));
}

/**
 * Partner 不该看到定时任务:它暴露的是**私域自动化的节奏与产能编排** ——
 * 哪些 job 在跑、跑给谁、用什么模型。与项目 scope 无关,没有"部分可见"的切法,
 * 所以是整体拒绝(fail-closed)而不是逐条裁剪。
 */
export function sanitizeCronJobs(): CronJobProjection[] | null {
  return null;
}
