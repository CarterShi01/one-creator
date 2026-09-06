import type { ProjectIntentGraph } from "./authority-read.js";

/**
 * Read-model 契约(脊柱)—— 逐字落自
 * one-creator: docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §3。
 *
 * 这是 **三条 worktree 的公共接口**(infra 域由 infra 读面填,intents 与项目 memory 由
 * team/memory 线填)。**不许在本仓擅改字段** —— 要改先回私域(创始人 / 主控 CC)对齐。
 *
 * 页面契约只消费按资源组合的投影；不写任何真相源(§0 法则 2)。
 */

/**
 * Project Intent 的三个形状原生住在 authority read contract。
 * 在此再导出一次,是因为前端的契约入口 `web/src/types.ts` 只 re-export
 * 本文件 —— 让意图页不必绕过入口去直接 import authority read 契约。
 */
export type { DeskProjection, ProjectIntentEdge, ProjectIntentGraph, ProjectIntentNode } from "./authority-read.js";

export interface FocusFrame {
  mainline: string;
  weekly: string[];
  notdoing: string[];
  /** Stable targets are optional; display text alone is never treated as identity. */
  mainline_ref?: string;
  weekly_refs?: string[];
}

/**
 * 一个**领域**(ADR 0076)。频道位置:消息 → **目标(领域→目标两层)** → 项目 → 团队 → 基础设施。
 *
 * 四层注意力模型:领域(永续·有配额)→ 目标(季·有期限)→ 项目(周·有成本产出)→ 消息(实时·有 severity)。
 *
 * **领域永远不会 `done`** —— 健康或不健康,不会“完成”。这是它与 GoalCard 的分界线。
 */
export interface AreaCard {
  slug: string;
  title: string;
  /** 领域为什么长期存在。对象定义必填。 */
  why: string;
  /** 什么算健康的维持型判据。 */
  standard: string;
  /**
   * 注意力配额 %。**只读展示** —— 前端不得有任何编辑控件。
   * 理由(Goodhart,ADR 0073 裁决 D → 0076 搬到领域):错配度 = |实际份额 − budget|
   * 是 project-learner 被考核的产出;如果它能改 budget,就能通过调配额让错配自动消失。
   * **指标不能被被测者修改。**
   */
  budget: number;
  /**
   * 实际份额 %。**null = 算不出来**,不是 0。与 ProjectCard 的计数同一条纪律。
   *
   * ★ 0076 后它是**精确值不是近似** —— 项目 `area` 单值归属唯一,
   * 不再需要 0073 §5.2 那个“挂 N 个目标就把权重均分”的认输式近似。
   */
  actual_share: number | null;
  /** |actual_share − budget|。actual_share 为 null 时同为 null。 */
  mismatch: number | null;
  /** mismatch 分档。null = 不可知。阈值来自私域 thresholds.yaml。 */
  level: null | "ok" | "warn" | "high";
  /**
   * 份额的**基准** —— `cost+cards`(设计完全体)或 `cards-only`(仅按卡动估算)。
   * ★ 前端**必须把 cards-only 显式标出来** —— 否则读的人会把估算当成 token 份额读,
   * 那就是**把估算当测量**。全仓目前没有 per-project token 源(见 B5 §1.3)。
   */
  basis?: "cost+cards" | "cards-only" | null;
  status: "active" | "paused" | "archived";
  /**
   * 该域的**一等对象**名词(ADR 0076 裁决 C),例:`Signal` `Idea` `Opportunity`。
   * 它们回答的是“这个域里的东西叫什么”—— UI 里必须能看到,否则座舱会退化成监控面板。
   * ★ 列出来≠已实现 —— `objects_backed` 才回答“它在代码里有没有底座”。
   */
  objects: string[];
  /**
   * 这些一等对象里有多少已经有底座(该域下至少一个活项目)。
   * `false` = 只在声明里有名字,没有任何东西在实现它 —— **这就是一张 gap 卡。**
   */
  objects_backed: boolean;
  /** 挂在该领域下的目标 slug。空 = 这个域这一季没有落点(也是一种 gap)。 */
  goals: string[];
  /** 归属该领域的项目 slug。 */
  projects: string[];
  /** 有才需你 → 驱动频道徽标;无则不显示。同 ProjectCard.attention。 */
  attention?: { severity: Severity; note: string };
}

/**
 * 一个**目标**(ADR 0073 建,0076 改)—— 某领域在这一季的落点。
 *
 * 与 AreaCard 的分界线:**目标有终点**(horizon + 验收),领域没有。
 * ★ **它身上没有 budget** —— 配额住领域。想看分母去 AreaCard。
 */
export interface GoalCard {
  slug: string;
  title: string;
  /** 这一阶段为什么值得做。 */
  why: string;
  /** 属于哪个领域(单值)。权威记录未归属时可能缺失 → UI 归到“未归属”。 */
  area?: string;
  horizon?: string;
  /** 可验证的成果判据。 */
  success: string[];
  /** horizon 已过 —— **不依赖页面组合**,只看声明与今天。 */
  horizon_expired: boolean;
  /** 领域有 `paused`,目标没有 —— 目标只会在跑 / 完成 / 放弃。 */
  status: "active" | "done" | "dropped";
  /** 挂在该目标下的项目 slug。空 = **只在嘴上的目标**(一张 gap 卡)。 */
  projects: string[];
  /** 有才需你 → 驱动频道徽标;无则不显示。同 ProjectCard.attention。 */
  attention?: { severity: Severity; note: string };
}

export type Severity = "critical" | "high" | "info" | "ok";
export type MessageGroup = "decision" | "digest" | "workflow" | "external" | "infra" | "cost";

export interface Ref {
  label: string;
  href: string;
}

export interface MessageItem {
  id: string;
  severity: Severity; // 排序 + 色条
  group: MessageGroup; // 次级筛选镜,不是主切分
  summary: string; // 四字段①:为什么现在要看
  evidence_ref: Ref; // 四字段②:证据在哪(inspect)
  action_ref?: Ref; // 四字段③:操作在哪(route)
  guide?: string; // 四字段④:到了做什么、完成回写什么
  /** source = 必须在原始工作对象中解决，不能用分诊“完成”掩盖。 */
  resolution?: "source" | "acknowledge";
  /** Explicit V1 communication semantics; old projections omit these during migration only. */
  mode?: "action_required" | "update";
  blocking?: boolean;
  producer_id?: string;
  signal_type?: string;
  subject_refs?: string[];
  occurred_at?: string;
  origin?: { kind: "project" | "team" | "infra" | "notebook"; slug: string; label: string }; // 老家(指回)
}

export interface ProjectGroup {
  key: string;
  label: string;
  projects: ProjectCard[];
}

export interface ProjectCard {
  slug: string;
  title: string;
  category: string; // project/core/labels.yaml 的闭集:os / venture / knowledge / growth / ops / lab
  /**
   * 该项目归哪个领域(**单值**,ADR 0076)。与 `category` 不同:
   * category 是"这是什么类型的项目",area 是"它吃的是哪个域的注意力配额"。
   * 两者高度重叠(ADR 0076 明确延后了废 `category` 的裁决)—— UI 上以 area 归组为主。
   */
  area?: string;
  substrate: "t0" | "t1" | "t2";
  /**
   * 项目声明里的**唯一路由面**(`project/core/<slug>.yaml` 的 description)——
   * "什么样的活派到这里"。它是项目卡上最该出现的一段字:没有它,一屏项目卡就只剩标题,
   * 既回答不了"我正在用能力干什么",也回答不了"这件事该派给谁"。
   */
  description?: string;
  division?: string; // 归属职能(值域复用 team/core/labels.yaml)
  exposure?: "private" | "public"; // ADR-0066 单向门
  board?: string;
  attention?: { severity: Severity; note: string }; // 有才需你 → 驱动域徽标;无则默认不显示
  /**
   * 实例数(库存,**只在项目下钻里显示,绝不进导航徽标** —— 徽标只回答"有几条需要你")。
   *
   * ★ **`null` = 不知道,`0` = 确实没有。二者语义不同,前端必须区分:null 显示 "—"。**
   *
   * 为什么值得为此改契约(brief B5):看板查询此前只返回单板，只有恰好等于
   * `pipeline.board` 的那个项目拿得到真数,其余全被写成 0。把"不知道"编码成 0,
   * 会让下游(project-learner)看到"这个目标份额 0%"就建议你砍掉它 ——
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
  /** 该项目服务哪些目标(多对多、**可空**,ADR 0073)。空 = 维护型项目,只挂领域。 */
  goals?: string[];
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
  memory_ref?: Ref; // 项目 memory(team/memory 线)
  /** 项目 brain-side home 下的记忆/文档索引。metadata-only,不含正文。 */
  memory_refs?: Ref[];
  /** 与该项目相关的 resource 索引。metadata-only,不含正文。 */
  resource_refs?: Ref[];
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
