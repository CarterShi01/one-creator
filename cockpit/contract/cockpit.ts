import type { ProjectIntentGraph } from "./authority-read.js";

/**
 * Read-model 契约(脊柱)—— 逐字落自
 * one-creator: docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §3。
 *
 * 这是前后端之间的公共接口；页面只消费按资源组合的投影。
 *
 * 页面契约只消费按资源组合的投影；不写任何真相源(§0 法则 2)。
 */

/**
 * Project Intent 的三个形状原生住在 authority read contract。
 * 在此再导出一次,是因为前端的契约入口 `web/src/types.ts` 只 re-export
 * 本文件 —— 让意图页不必绕过入口去直接 import authority read 契约。
 */
export type { ProjectIntentEdge, ProjectIntentGraph, ProjectIntentNode } from "./authority-read.js";

export interface FocusFrame {
  mainline: string;
  weekly: string[];
  notdoing: string[];
  /** Stable targets are optional; display text alone is never treated as identity. */
  mainline_ref?: string;
  weekly_refs?: string[];
}

export type Severity = "critical" | "high" | "info" | "ok";

export interface Ref {
  label: string;
  href: string;
}

export interface ProjectGroup {
  key: string;
  label: string;
  projects: ProjectCard[];
}

export interface ProjectCard {
  slug: string;
  title: string;
  status: "active" | "paused" | "archived";
  parent?: string;
  types: string[];
  tags: string[];
  /**
   * 项目声明里的**唯一路由面**(`project/core/<slug>.yaml` 的 description)——
   * "什么样的活派到这里"。它是项目卡上最该出现的一段字:没有它,一屏项目卡就只剩标题,
   * 既回答不了"我正在用能力干什么",也回答不了"这件事该派给谁"。
   */
  description?: string;
  exposure?: "private" | "public"; // ADR-0066 单向门
  attention?: { severity: Severity; note: string }; // 有才需你 → 驱动域徽标;无则默认不显示
  /**
   * 实例数(库存,**只在项目下钻里显示,绝不进导航徽标** —— 徽标只回答"有几条需要你")。
   *
   * ★ **`null` = 不知道,`0` = 确实没有。二者语义不同,前端必须区分:null 显示 "—"。**
   *
   * 为什么值得为此改契约(brief B5):看板查询此前只返回单板，只有恰好等于
   * `pipeline.board` 的那个项目拿得到真数,其余全被写成 0。把"不知道"编码成 0,
   * 会让下游把未知当成空闲并给出错误建议 ——
   * 而事实只是看板没接线。**这不是洁癖,是它会开出错误的方子。**
   */
  running: number | null;
  blocked: number | null;
  ready: number | null;
  /**
   * ADR-0065 裁决 A:**实例归项目**。正在跑的 cron、正在干活的手、某条 workflow,
   * 都是"某个项目在动用某项能力",所以它们的落点在这里,不在基础设施
   * (基础设施只回答"我有没有 cron 这项能力")。
   */
  instances?: ProjectInstance[];
  /**
   * 该项目的**意图图索引**(ADR 0109)—— 这个项目想逼近什么、哪些边界不可破、
   * 哪些判断还只是前提、哪些决定已经生效。metadata-only,不含节点正文。
   *
   * ★ `null` = **读不到**(源不可达 / 未绑 `$OC_PROJECT_INTENT_STORE` / 越权);
   *   `{nodes: []}` = 权威确认这个项目一条意图都没有。**二者渲染必须不同** ——
   *   与 `running` 的 null/0 同一条纪律。
   *
   * 这是 Project 内部的规范图；声明写提案走独立写接口，不进入页面读模型。
   */
  project_intent?: ProjectIntentGraph | null;
}

export interface ProjectInstance {
  kind: "cron" | "workflow" | "hand" | "card";
  name: string;
  state: "running" | "blocked" | "ready" | "dead";
  detail?: string;
  /** Stable authority-provided target. Omitted rather than inferred from name. */
  ref?: string;
}

export interface TeamSummary {
  roles: number;
  divisions: { key: string; label: string; count: number }[];
  /**
   * 资源门户(one-creator `docs/design/30-interfaces/cockpit.md`)在座舱里的落地面。
   *
   * 心智铉死在那份设计里:**team = 资源管理器**——资源是一等公民,角色是消费者。
   * 故这里既给 roster(我有谁)也给 resources(我有什么本事)+ 两者的复用关系。
  * 源失败时为 `undefined`,团队频道显示不可用,不回退到角色计数。
   */
  portal?: TeamPortal;
}

export interface TeamPortal {
	  stats: {
	    roles: number;
	    resources: number;
	    by_kind: { kind: string; count: number }[];
	    marketplaces: number;
	    pending_drafts?: number;
	  };
	  roster: TeamRole[];
	  resources: TeamResource[];
	  drafts?: TeamResourceDraft[];
	  ops?: TeamOpsOverview;
	  /** 已归一成"需要你处理"的治理项(L6 体检)——团队频道唯一的异常来源。 */
	  health: TeamHealthItem[];
	}

export interface TeamOpsOverview {
  providers: TeamOpsProvider[];
  runs: TeamOpsRun[];
  routines: TeamOpsRoutine[];
  tasksets: TeamOpsTaskset[];
  stats: { candidates: number; active_routines: number; reviewed_tasksets: number };
}

export interface TeamOpsProvider {
  name: string;
  kind: string;
  status: string;
  capabilities: string[];
  authority_ceiling: string;
  scheduler: string;
  scheduler_available: boolean;
  adopt_exposed: boolean;
}

export interface TeamOpsRun {
  run_id: string;
  provider: string;
  operation: string;
  skill: string;
  taskset_id?: string | null;
  routine_id?: string | null;
  status: string;
  accepted: boolean;
  gate_action?: string | null;
  baseline?: number | null;
  candidate?: number | null;
  n_tasks?: number | null;
  n_sessions?: number | null;
  started_at?: string | null;
  ended_at?: string | null;
  requested_by?: string | null;
  has_proposal: boolean;
  draft_id?: string | null;
}

export interface TeamOpsRoutine {
  routine_id: string;
  name: string;
  operation: string;
  provider: string;
  skill: string;
  taskset_id: string;
  backend: string;
  model?: string;
  max_tasks: number;
  edit_budget: number;
  schedule: { kind: "daily"; hour: number; minute: number };
  authority_ceiling: string;
  status: string;
  created_by?: string;
  created_at?: string;
}

export interface TeamOpsTaskset {
  taskset_id: string;
  skill: string;
  reviewed: boolean;
  reviewed_by?: string;
  reviewed_at?: string;
  note?: string;
  n_sessions: number;
  task_count: number;
}

export interface TeamResourceDraft {
  draft_id: string;
  kind: string;
  status: string;
  source?: string;
  created_at?: string | null;
  created_by?: string | null;
  project?: string | null;
  role?: string | null;
  title: string;
  reason: string;
  effect?: string;
  name?: string | null;
  target_scope?: string | null;
  targets: { layer?: string; path?: string; object_ref?: string }[];
  legacy?: Record<string, unknown>;
}

export interface TeamRole {
  name: string;
  graph_version?: import("./team-tree.js").TeamGraphVersion;
  division: string;
  hand: string;
  project?: string;
  is_orchestrator: boolean;
  does: string;
  /** 已 resolve 的资源,按 kind 分组;前端只渲染。 */
  resources: { kind: string; names: string[] }[];
  resource_count: number;
}

export interface TeamResource {
  name: string;
  kind: string; // skill | mcp | cc-plugin | command | hook
  does?: string;
  source?: string; // marketplace / 来源声明
  division?: string;
  /** 反向依赖 = 哪些角色 resolve 到它(复用计数)。 */
  consumers: string[];
  /** 组级 binding 就近继承得到的那一部分(v2 selector 独有信号)。 */
  inherited: string[];
  orphan: boolean; // 0 消费者
}

export interface TeamHealthItem {
  kind: "orphan" | "thin_role" | "no_desc" | "dup_desc";
  name: string;
  detail: string;
  severity: Severity;
}

export type InfraCategory = "机器" | "硬件" | "手" | "机制" | "账号";

export interface InfraGroup {
  category: InfraCategory;
  items: InfraCapability[];
}

export interface InfraCapability {
  name: string;
  ref: string;
  title?: string;
  description?: string;
  domain?: string; // 仅"机制":调度编排/知识存储/接入IO/路由调用
  // 说明书(静态)
  layer: string;
  platform?: string;
  engine?: string;
  machine_ref?: string;
  status?: "active" | "planned" | "offline" | "retired";
  modes?: ("interactive" | "headless" | "service")[];
  declared_in?: string;
  recover_how?: string;
  // 管理指标(存量)
  presence: boolean;
  health: "ok" | "red" | "skip" | "unknown";
  critical: boolean;
  freshness?: string;
  // 关系派生(docs/design/70-operations/operations.md)
  /** 每条断言的明细。空数组 = **没有任何断言看着它**,这就是 `unverified` 缺口的判据。 */
  expectations: InfraExpectation[];
  /** 这条红会让哪些能力失能 —— 异常带用它排序:先修波及面大的。 */
  impacted_capabilities: string[];
}

export interface InfraExpectation {
  name: string;
  severity: "critical" | "warn";
  state: "ok" | "red" | "skip" | "unknown";
  detail: string;
  source: "declared" | "derived";
}
