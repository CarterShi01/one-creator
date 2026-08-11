import type { AuditStatus } from "./receipt.js";

/**
 * 看板面契约(Card 层)—— ADR 0083「看板切能力」。
 *
 * 与 `work-item.ts`(WorkItem 粗粒度业务对象)**并列,不合并**:看板是 Card 层的执行细节,
 * DAG 刻意**不上卷到 WorkItem 层**(合并会污染两边的读模型)。
 *
 * Card/DAG 真相源在 Storage Work Unit 的 Backlog markdown；claim/Run 定序在 Brain oc.db。
 * 正文(body / comments / result / worker context)**不在本契约里** —— 它走按需端点,
 * 因为快照恒 metadata-only(ADR 0062,一个字不放松)。
 */

/**
 * 契约状态闭集 = Backlog adapter 的 **6 个生产态** + `archived`(退场态) + `unknown`。
 *
 * ★ 2026-08-01 修订(原为 5 态,把 triage/todo 归并进了 ready):
 * 看板要在 Cockpit 里**原生呈现**,列就必须与 Hermes 一致(上游 `BOARD_COLUMNS` 六列)。
 * 归并 triage/todo 会让「还没被分诊」和「已就绪」堆在同一列,人分不出哪些没被看过。
 * 归并现在只用于消灭**真实存在**的 legacy 值(`scheduled`→todo · `review`→blocked)。
 *
 * 归并发生在 **Brain 投影侧**(`brain-mcp/kernel/boundary/egress.py::board_status`),不在前端 ——
 * 否则每个消费者都要自带一份映射表,漂了都不知道。认不出的值一律 `unknown`,
 * **绝不兜进 `ready`**:把一张 done 卡显示成待办,比显示成 unknown 危险得多。
 */
export const BOARD_CARD_STATUS = [
  "triage",
  "todo",
  "ready",
  "running",
  "blocked",
  "done",
  "archived",
  "unknown",
] as const;

export type BoardCardStatus = (typeof BOARD_CARD_STATUS)[number];

/**
 * 看板列序 = OC Backlog adapter 的 `BOARD_COLUMNS` 原序。
 *
 * `archived` 与 `unknown` 刻意**不成列**:前者是退场态,
 * 后者是「我们没认出来」—— 给它一列等于把故障做成常态。
 */
export const BOARD_COLUMNS = [
  "triage",
  "todo",
  "ready",
  "running",
  "blocked",
  "done",
] as const;

export type BoardColumn = (typeof BOARD_COLUMNS)[number];

/** 看板上的一张卡(metadata-only)。 */
/**
 * 一张卡上的**领取租约**(S4f,2026-08-11)。
 *
 * ★ 这一列**只能由 OC 出**:Backlog 没有 lease 概念,Hermes 也没有 holder 身份。
 *   座舱上"这张卡现在谁占着、还有多久过期"是人判断**要不要插手**的第一信息 ——
 *   一张 running 卡究竟是"有人正在做"还是"某只手崩了、租约还没过期",
 *   在此之前座舱是分不出来的。
 *
 * `expires_in_s` 是**服务端算好的剩余秒数**,不是绝对时间戳:前端不该拿本地时钟去减
 * 服务端时间(两边时钟不同步时会算出负数或虚假的"还很久")。
 *
 * 刻意**不出** run_id:卡上已经有一个 `run_id`(run-id 守卫用),租约里再出一个会让
 * 消费者分不清该信哪个。租约的 run_id 是内部定序用的,不是给人看的。
 */
export interface CardLease {
  /** `user/hand` —— 谁占着。 */
  holder: string;
  /** 剩余秒数;拿不到是 `null`。 */
  expires_in_s: number | null;
}

export interface BoardCardBrief {
  id: string;
  title: string;
  assignee: string | null;
  status: BoardCardStatus;
  /**
   * = Brain 当前 Run id。写动作必须**原样回传**它做 run-id 守卫(ADR 0010)。
   * `null` = 这张卡当前没有活跃 run,**不是 0**。
   */
  run_id: number | null;
  /** 领取租约;`null` = 当前没有人占着(或租约已过期)。见 `CardLease`。 */
  lease: CardLease | null;
}

/**
 * 看板列里的卡。
 *
 * ⛔ 2026-08-11(ADR 0112):`priority` 字段删除,卡级 priority 整个退役。
 *
 * 原注释解释的是「为什么刻意不把 priority 提到 `BoardCardBrief` 上」——
 * 因为图节点那条白名单不出它,提上去会让消费者对图来源的卡一律渲染空白。
 * 那个顾虑现在**从根上消失了**:Brain 侧的两条白名单都不再出 priority。
 *
 * 判据(见 `persona.py::BOARD_WRITES` 上方):写了没人读(新后端没有一处按它排序)、
 * 座舱故意不渲染它、真正在排序的那根轴是上一层的
 * `workItemPriority(labels) = impact*4 + urgency`,而且 0–5 → High/Medium/Low
 * 的映射一直是有损的。
 *
 * 本接口暂时与 `BoardCardBrief` 完全一致,**刻意保留**而不是收成一个别名:
 * 「看板列的卡」与「图节点的卡」是两条独立的出境白名单,今天恰好同形不等于
 * 明天也同形 —— 合并了,下次任一侧加字段都要先把类型再拆回来。
 */
export type BoardColumnCard = BoardCardBrief;

/**
 * 一块板的六列投影。
 *
 * 与快照里的 `work_pipeline`(单板三栏摘要,喂大脑用)**并列不合并** ——
 * 那个是摘要,这个是人要操作的板。
 */
export interface BoardProjection {
  board: string;
  /** 事件游标。 */
  cursor: number;
  columns: Record<BoardColumn, BoardColumnCard[]>;
  /**
   * 逐列截断标志。**前端必须显式呈现** —— 看板最容易骗人的方式就是只显示前 N 张
   * 却让人以为是全部,然后照着一个不完整的板做决定。
   */
  truncated: Record<BoardColumn, boolean>;
  recent_events: Array<{
    id: number;
    card: string;
    kind: string;
    created_at: string | null;
    need?: string;
  }>;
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
 * 看板写动作闭集 —— **七个**(ADR 0083 原四动作 + 2026-08-03 放行三动作)。
 *
 * 不放行(逐条理由见 ADR 0083 §3,这三条是**逐条判过**的安全裁决,不是缺口):
 * · `claim` —— 认领是执行手的动作,人去 claim 会与 Hermes dispatcher 抢同一个 run;
 * · `sweep` —— 家务原语,不是工作面;
 * · 改依赖边 —— 改图 = 改执行计划,风险等级完全不同。
 *
 * ★ 2026-08-03:`unblock` / `reassign` / `priority` **已放行**。
 *   (`priority` 已于 2026-08-11 整个退役 —— ADR 0112,不再是"放行"问题。)
 *   0083 §3 曾把它们记作「Brain 侧当前确实没有对应工具」——那是**功能缺口被误记成安全裁决**
 *   (`kb.unblock_task` 一直都在,`selftest_workflow.py` 也一直在用),按 ADR 0071
 *   「属功能限制 → 删掉」补上。真相源是 `brain-mcp/kernel/boundary/persona.py::BOARD_WRITES`。
 *
 *   为什么非补不可:`egress.decision_queue` 把 blocked 卡派生成「等你 YES」队列,
 *   那是座舱 exception-first 的核心面。没有 unblock,座舱把事推到你面前却给不了动作 ——
 *   只能跳 hermes-webui,而它绑 127.0.0.1、公网终端够不到。
 *
 * ✅ S2 已落地:本表是**生成物**(`board-actions.gen.ts`)。下面的 `satisfies` 继续保证
 *   「生成物加了成员却忘了补形状」会在 tsc 当场红 —— 生成解决成员同步,`satisfies` 解决形状齐备。
 */
// ★ 闭集本体由 `tools/gen-cockpit-artifacts.py` 从 `persona.py::BOARD_WRITES` 生成
//   (S2)。这里只**转出**,不再手写 —— 手写那份正是 S0-2 修的那类漂移的成因。
export { BOARD_ACTIONS } from "./board-actions.gen.js";
import { BOARD_ACTIONS } from "./board-actions.gen.js";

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
  | (BoardActionTarget & { action: "board.cancel" })
  // ★ 放行三动作的 `expected_run_id` 是**可选**的,与 Brain 签名一致 —— 这不是放松守卫。
  //   complete/block 必然作用在一张**在跑**的卡上,故必有 run;而 blocked 卡可能从未跑过
  //   (`gate: human` 的人闸卡就是),要求它反而会让这类卡永远解不开。
  //   传了就核对,没传由 Brain 的 `_guard_card` 用状态守卫兜(unblock 还额外要求「仍是 blocked」)。
  | (BoardActionTarget & {
      action: "board.unblock";
      reason?: string;
      expected_run_id?: number;
    })
  | (BoardActionTarget & {
      action: "board.reassign";
      assignee: string;
      expected_run_id?: number;
    })
  /**
   * 待人项答复(2026-08-06)。**它是这个闭集里唯一不映到 `kanban_*` 的动作** ——
   * 映的是 `work_respond`,因为答复要按 source 分派恢复(热:respond 回 live run /
   * 冷:靠卡上下文送达),那是 brain 的事,不是看板原语。
   *
   * `option_id` 是 ACP 的 `optionId`(permission 类);`text` 是 input 类的答复。
   * 两者恰好给其一 —— 都不给就是什么都没答,**不兜底不猜**。
   */
  | (BoardActionTarget & {
      action: "board.respond";
      request_id: string;
      option_id?: string;
      text?: string;
    });

/**
 * 构建期不变式(A3):闭集里每个成员都必须有请求形状。
 * 生成物/手写表加了成员却忘了补 union,`tsc` 在这里当场红,而不是等用户点完才发现没落盘。
 */
const _BOARD_ACTION_SHAPES = {
  "board.comment": {} as Extract<BoardActionRequest, { action: "board.comment" }>,
  "board.complete": {} as Extract<BoardActionRequest, { action: "board.complete" }>,
  "board.block": {} as Extract<BoardActionRequest, { action: "board.block" }>,
  "board.cancel": {} as Extract<BoardActionRequest, { action: "board.cancel" }>,
  "board.unblock": {} as Extract<BoardActionRequest, { action: "board.unblock" }>,
  "board.reassign": {} as Extract<BoardActionRequest, { action: "board.reassign" }>,
  "board.respond": {} as Extract<BoardActionRequest, { action: "board.respond" }>,
} satisfies Record<BoardAction, { action: BoardAction }>;
void _BOARD_ACTION_SHAPES;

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

/**
 * 定时任务(cron)—— **快照层**投影。
 *
 * 真相源在 hermes-agent 的 `cron.jobs`(webui 的 `/api/crons` 读的是同一份)。
 * 它回答的是「**系统在我不看的时候自己在干什么**」:哪些 job 在排期、下次何时跑、
 * 上次跑成什么样。
 *
 * ★ 这里**没有** `prompt` / `script` / `workdir` 字段,是刻意的:
 * job 的 prompt/script 是**自由文本**且**定时、无人在环**地成为 agent 指令。
 * 快照是常驻的、每个消费者都拿得到 —— 正文不该长驻在那里。Brain 的构造式白名单
 * 只出存在性(`has_prompt` / `has_script`);`workdir` 是私域绝对路径,同样不出。
 *
 * 正文与写动作在 **`contract/cron.ts`** —— 它们是**按需**的(点开某个 job 才拉、才发),
 * 与 ADR 0083 的 `kanban_card` 同一条「正文只在按需路径上出」的纪律。
 */
export const CRON_STATE = ["idle", "running", "disabled", "error", "unknown"] as const;

export type CronState = (typeof CRON_STATE)[number];

export interface CronJobProjection {
  id: string;
  name: string;
  /** cron 表达式(`0 3 * * *`)—— 结构化调度事实,不是正文。 */
  schedule: string;
  schedule_display: string | null;
  enabled: boolean;
  /** `enabled=false` **压过**一切:关掉的 job 显示成 idle 会让人以为它今晚还会跑。 */
  state: CronState;
  next_run_at: string | null;
  last_run_at: string | null;
  last_status: string | null;
  /** 已经过 `error_text()` 剥掉绝对路径。 */
  last_error: string | null;
  profile: string | null;
  model: string | null;
  provider: string | null;
  skills: string[];
  deliver: string | null;
  repeat: boolean | null;
  /** `true` = 纯脚本、不喂大脑 → 属于**可控**的那一档,UI 上值得区分。 */
  no_agent: boolean;
  /** 只出存在性,不出正文。 */
  has_prompt: boolean;
  has_script: boolean;
}
