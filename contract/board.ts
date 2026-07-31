import type { AuditStatus } from "./receipt.js";

/**
 * 看板面契约(Card 层)—— ADR 0083「看板切能力」。
 *
 * 与 `work-item.ts`(WorkItem 粗粒度业务对象)**并列,不合并**:看板是 Card 层的执行细节,
 * DAG 刻意**不上卷到 WorkItem 层**(合并会污染两边的读模型)。
 *
 * 真相源恒在 Hermes kanban;本仓只投影,永不持有状态。
 * 正文(body / comments / result / worker context)**不在本契约里** —— 它走按需端点,
 * 因为快照恒 metadata-only(ADR 0062,一个字不放松)。
 */

/**
 * 契约状态闭集 = Hermes 5 个生产态 + `unknown`。
 *
 * legacy 值(`todo` / `scheduled` / `triage` / `review`)的归并发生在 **Brain 投影侧**
 * (`brain-mcp/gate/egress.py::board_status`),不在前端 —— 否则每个消费者都要自带
 * 一份映射表,漂了都不知道。认不出的值一律 `unknown`,**绝不兜进 `ready`**:
 * 把一张 done 卡显示成待办,比显示成 unknown 危险得多。
 */
export const BOARD_CARD_STATUS = [
  "ready",
  "running",
  "blocked",
  "done",
  "archived",
  "unknown",
] as const;

export type BoardCardStatus = (typeof BOARD_CARD_STATUS)[number];

/** 看板上的一张卡(metadata-only)。 */
export interface BoardCardBrief {
  id: string;
  title: string;
  assignee: string | null;
  status: BoardCardStatus;
  /**
   * = Hermes `current_run_id`。写动作必须**原样回传**它做 run-id 守卫(ADR 0010)。
   * `null` = 这张卡当前没有活跃 run,**不是 0**。
   */
  run_id: number | null;
}

/** 子图里的一个节点:卡 + 它在图里的层号。 */
export interface CardGraphNode extends BoardCardBrief {
  /** 距根卡的最大跳数。渲染直接按它分层 —— 所以前端不需要任何布局算法。 */
  depth: number;
}

/**
 * 一张 Card 执行子图 = 根卡 + 它**依赖的**全部祖先卡。
 * 边 `parent → child` 的语义是「child 依赖 parent」(parent 先完成)。
 */
export interface CardGraph {
  board: string;
  root_id: string;
  cards: CardGraphNode[];
  /** 两端都在 `cards` 里的边才会出现 —— 悬空边在 Brain 侧已被丢弃。 */
  links: Array<{ parent: string; child: string }>;
  /**
   * 图被截断。**前端必须显式呈现**(ADR 0083 C3):装作完整
   * = 让人照着不完整的图做决定。
   */
  truncated: boolean;
}

/**
 * 卡详情 —— **只从按需端点来,永远不在快照里**(ADR 0083 C1)。
 * 它带正文,而快照恒 metadata-only。
 */
export interface BoardCardDetail extends BoardCardBrief {
  body: string | null;
  result: string | null;
  parents: Array<{ id: string; result: string | null }>;
  comments: Array<{ author: string; body: string }>;
  attachments: Array<{ filename: string; content_type: string; size: number }>;
}

/**
 * 看板写动作闭集 —— **恰好四个**。
 *
 * 不放行(逐条理由见 ADR 0083 §3):
 * · `claim` —— 认领是执行手的动作,人去 claim 会与 Hermes dispatcher 抢同一个 run;
 * · `sweep` —— 家务原语,不是工作面;
 * · 改依赖边 —— 改图 = 改执行计划,风险等级完全不同;
 * · 解除阻塞 / 改指派 / 改优先级 —— Brain 侧当前确实没有工具,不假装有。
 */
export const BOARD_ACTIONS = [
  "board.comment",
  "board.complete",
  "board.block",
  "board.cancel",
] as const;

export type BoardAction = (typeof BOARD_ACTIONS)[number];

interface BoardActionTarget {
  board: string;
  task_id: string;
}

export type BoardActionRequest =
  | (BoardActionTarget & { action: "board.comment"; body: string })
  | (BoardActionTarget & {
      action: "board.complete";
      result: string;
      summary?: string;
      expected_run_id: number;
    })
  | (BoardActionTarget & {
      action: "board.block";
      reason: string;
      expected_run_id: number;
    })
  | (BoardActionTarget & { action: "board.cancel" });

/**
 * 写动作结果。
 *
 * ★ `stale: true` 的处理是**契约,不是实现建议**(ADR 0083 C2):
 * 禁止自动重试、禁止静默吞掉、禁止以成功呈现。只能刷新该卡并告知人
 * 「这张卡已被推进」。Hermes dispatcher 与人**同时**在写这张表,
 * run-id 守卫是唯一保护 —— 吞掉它等于把并发保护废掉。
 */
export interface BoardActionResult {
  ok: boolean;
  /** run-id 守卫拒绝:期望的 run 已不是当前 run。 */
  stale?: boolean;
  note?: string | null;
  audit?: AuditStatus;
}
