/**
 * L2 会话契约 —— 权威设计见 `one-creator/docs/design/action-plane.md` §5.4。
 *
 * ## 一句话:panel **一个字节都不存**
 *
 * 会话索引住私域(brain-mcp `session_*` 工具 → `hermes-home/cockpit/sessions/`),
 * panel 只是转发。判据是 §5.1 那条:「凡是需要**记住**的交给私域;凡是**这一屏之内答完**的
 * 留在 panel」—— 会话持久化按定义就是"记住"。
 *
 * 落 panel 的代价是实在的:panel 跑在公网暴露机上、设计上无持久状态,放那儿等于
 * ① 给公网面加第一个落盘文件 ② 换机器/重装即丢 ③ 被攻陷时连历史一起丢。
 *
 * 私域侧也**只存索引与每轮问题原文,不存答案正文** —— 答案在 panel 的 `BotRunStore` 里、
 * 有 TTL(终态 24h)。过期之后列表仍答得出"我当时问了什么",答案则诚实标成已过期,
 * **不从别处伪造一份**。「cockpit 不持对话真相」这条铁律在多轮会话下依然成立。
 *
 * `hermes_session_id` 为 null = 还没接上 Hermes `SessionDB`;接上之后是**加字段**不是搬家 ——
 * 因为索引已经和它同侧了。
 *
 * ## `anchor` 是能超过 ChatGPT 的地方
 *
 * 长周期对话几乎总是围绕**某个具体对象**:某个项目、某个 idea、某个 WorkItem。
 * 挂靠之后,会话列表不是一条扁平时间线,而是**按对象聚合** —— 在 projects 视图打开某项目,
 * 直接看到"关于它的历次对话"。ChatGPT 做不到,因为它没有对象体系。
 * **别抄那条扁平列表,那是它的妥协不是它的优点。**
 *
 * ## 边界(设计文档 §7.3)
 *
 * 1. 公网只留**活跃会话窗口**,历史按需从私域拉 —— cockpit 不做会话仓库。
 * 2. partner session 完全隔离:不共池、不可见对方列表(owner 隔离在私域侧执法,
 *    取别人的与不存在返回同一个 not_found)。
 * 3. 会话正文是**未经审查的自由文本**,与 `notebook/inbox/` 同一条隔离原则 ——
 *    只有经过上浮门的结论才有资格进 agent 注入面。故私域侧落点刻意在 `memories/` 之外
 *    (那是 git 备份白名单),代价是不进备份。
 */

import type { ActionRuntime } from "./action-flow.js";

/** 会话挂靠的对象类型。`idea` 不是五域之一,它是尚未成为项目的候选(见 `idea.appraise` 的分岔出口)。 */
export const SESSION_ANCHOR_KINDS = [
  "project",
  "workitem",
  "goal",
  "area",
  "idea",
] as const;
export type SessionAnchorKind = (typeof SESSION_ANCHOR_KINDS)[number];

export interface SessionAnchor {
  kind: SessionAnchorKind;
  /** 对象 slug / key。与 snapshot 里同名对象对齐,不另建一套地址。 */
  slug: string;
  label?: string;
}

export interface SessionRef {
  schema_version: 1;
  /** cockpit 侧标识,形如 `sess-<uuid>`。 */
  id: string;
  /**
   * 私域 Hermes 的 session 标识。**正文在那边** —— cockpit 只拿这个键去取。
   * 为空 = 这次会话还没在私域落地(例如 panel runtime 的一次性快答被"存为会话"之前)。
   */
  hermes_session_id: string | null;
  runtime: ActionRuntime;
  anchor?: SessionAnchor;
  /** 首轮问题裁出来的一行,只为列表可读;**不是**标题生成(那是 webui 应用层能力,见 §5.10)。 */
  preview: string;
  created_at: string;
  updated_at: string;
  /** 这条会话里跑过哪些行动。用于"这次对话最后落了什么"的回溯。 */
  flow_ids: readonly string[];
}

export interface SessionCreateRequest {
  /** 首轮输入。空串 = 开一条空会话(允许,但列表里显示为"未开始")。 */
  question: string;
  anchor?: SessionAnchor;
  /** 来自浮窗「升舱」时带上,把当前一次性问答作为首轮。 */
  adopt_run_id?: string;
}

/**
 * 会话里的一轮。**存问题文本 + run 指针,不存答案正文。**
 *
 * 为什么这么切:`BotRun` 有自己的 TTL(终态 24h),而会话要活得比它久。
 * 只留指针的话,三天后打开历史会看到一串空壳;把问题原文留下,至少"我当时问了什么"不会丢。
 * 答案正文则**尽力而为** —— run 还在就拉得到,过期了就诚实标成已过期,
 * 不从别处伪造一份(cockpit 不持对话真相,那条铁律不破)。
 */
export interface SessionTurn {
  question: string;
  run_id: string;
  flow_id?: string;
  at: string;
}

/** 列表项 = `SessionRef`;详情多带 turns。正文仍在私域/run store,这里只有指针与问题原文。 */
export interface SessionDetail extends SessionRef {
  turns: readonly SessionTurn[];
}

export interface SessionAppendTurnRequest {
  question: string;
  run_id: string;
  flow_id?: string;
}

/**
 * 会话列表的**分组**形态 —— 这是超过 ChatGPT 的那一点(见本文件头部)。
 *
 * `anchor == null` 的落进「未挂靠」一组,按最近更新倒序 —— 那一组才是 ChatGPT 那条扁平列表,
 * 它是**兜底不是主视图**:真正长周期的对话总是围绕某个对象,挂上去才找得回来。
 */
export interface SessionGroup {
  /** `null` = 未挂靠。 */
  anchor: SessionAnchor | null;
  sessions: readonly SessionRef[];
}

/**
 * 浮窗(常驻/PWA)与行动面的分工(设计文档 §6)。
 *
 * | | 浮窗 | 行动面 |
 * |---|---|---|
 * | 交互 | 一次性、无状态 | 多轮、有状态 |
 * | 能力 | 导航 + 问答 | 引导流程(编排 read + write) |
 * | session | **无**(ephemeral) | 有 |
 * | **写权限** | **零** | 有 |
 *
 * **浮窗零写权限**是一条干净的安全边界:所有写(含记录杂思)都在行动面。
 * 衔接点只有一个 —— 升舱:浮窗判断这是 L1 行动 → `ui.navigate` 送进行动面并预填。
 */
export const FLOATING_RAIL_WRITE_ALLOWED = false as const;
