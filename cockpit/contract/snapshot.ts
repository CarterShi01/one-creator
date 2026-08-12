import type {
  WorkItemBusinessStatus,
  WorkItemExceptionKind,
  WorkItemExecutionState,
  WorkItemLabels,
} from "./work-item.js";
import type { BoardProjection, CardGraph, CronJobProjection } from "./board.js";

/**
 * 私域 `GET /cockpit/snapshot` 的响应形状 —— 面板服务的**输入**契约。
 *
 * 权威源:one-creator `brain-mcp/app/http/cockpit_routes.py`,它就地调
 * `brain-mcp/app/snapshot.py::build()` + `brain-mcp/kernel/boundary/egress.py` 现取现返。
 *
 * ADR-0072 之后**没有 `brain/latest.json` 这份文件了**:跨域主路从 bus 邮筒换成
 * tailnet 隧道,公网不再持有任何私域数据副本。dumper 不是被废弃,是换了入口——
 * 退役的只有 `dump.py` / `apply.py` 那层传输,构造器与白名单照旧工作。
 *
 * 注意这**不是** read-model(CockpitSnapshot)。两者刻意不同构:
 * 快照是私域按真相源组织的、metadata-only 的投影;read-model 是按创始人注意力组织的。
 * 中间那一步转换在 `project.ts`,那里正是"上下文编译"发生的地方。
 */

export interface SourceStatus {
  ok: boolean;
  fetched_at?: string | null;
  error?: string | null;
}

export interface BrainSnapshot {
  schema_version: number;
  generated_at: string;
  generator: string;
  applied_intents: string[];
  sources: Record<string, SourceStatus>;

  focus: { main_thread?: string; week_top?: string[]; not_doing?: string[] };

  decision_queue: DecisionItem[];
  work_pipeline: WorkPipeline;
  /**
   * Hermes kanban 的活跃卡/run/event 元数据。缺省 = 私域未升级或源失败;
   * `[]` = 已查询且确认没有活跃运行。正文、result、event payload 均不在契约中。
   */
  runs?: BrainRunRecord[];
  /** Business WorkItems plus root-graph aggregates. Missing = source unavailable; [] = known empty. */
  workitems?: BrainWorkItemRecord[];
  /** 待人项(HITL)。缺省 = 源不可达;`[]` = 现在没有要你处理的。见 `BrainPendingItem`。 */
  pending?: BrainPendingItem[];
  /** Runner Node 心跳投影。缺省 = 源不可达；[] = 确认没有已登记节点。 */
  runners?: BrainRunnerNode[];
  /** P5 metadata-only receipt index. Missing = source unavailable or private side not upgraded. */
  records?: BrainRecord[];
  /**
   * Card 执行子图(ADR 0083)。每张图 = 一个 sink 卡 + 它依赖的全部祖先卡。
   *
   * ★ **缺省 = 该源不可达**(前端渲染源故障)；`[]` = 查过了、一张图都没有(渲染空态)。
   * 两者语义不同 —— 跟 `boards` / `goals` 同一条纪律。
   * metadata-only:正文走按需端点,不在快照里。
   */
  board_graphs?: CardGraph[];
  /**
   * 六列看板(ADR 0083)。每项 = 一块板的 triage/todo/ready/running/blocked/done。
   *
   * 与 `work_pipeline`(单板三栏摘要，嗂大脑用)**并列不合并** ——
   * 那个是摘要，这个是人要操作的板；少了 triage/todo 两列就分不出「未分诊」与「已就绪」。
   *
   * ★ **缺省 = 该源不可达**；`[]` = 查过了、一块板都没有。
   */
  boards_detail?: BoardProjection[];
  /**
   * 定时任务只读投影。真相源 = hermes-agent 的 `cron.jobs`。
   *
   * prompt / script 正文已在 Brain 的构造式白名单被挡下(ADR 0082 §4 不可控面)，
   * 这里只会拿到调度事实与存在性标志。
   *
   * ★ **缺省 = 该源不可达**；`[]` = 查过了、一个 job 都没有。
   */
  cron?: CronJobProjection[];
  /**
   * 每块板的卡状态 + 时间维度(ADR-0065 裁决 A · brief B5)。
   *
   * `work_pipeline` 是**单块板**的快照 —— 于是只有恰好等于 `pipeline.board`
   * 那个项目拿得到真数,其余全是 0,而 0 与“不知道”在类型上分不开。
   * 有了这一项,投影侧能按项目自己的 board 取。
   *
   * ★ `null` = 看板不可达(查不了)；`{}` = 查过了、一块板都没有；
   * 缺省 = 私域还没升级。**三者语义不同,投影层靠它们决定给 0 还是给 null。**
   */
  boards?: Record<string, BoardState> | null;
  cost: Record<string, unknown>;
  health: { components: HealthComponent[]; summary?: { total: number; red: number; critical_red: number } };
  /** `findings` = 声明有病(去改 YAML);`buckets[].health` = 服务有病(去重启)。两类修的地方不同,故并列不混。 */
  infra: { buckets: Record<string, InfraAtom[]>; findings?: string[] };
  projects: ProjectRecord[];
  /**
   * 领域声明(ADR 0076)—— 注意力配额的真相源。**分母住这里,不在 goals 上。**
   *
  * ★ **缺省 = 该源失败**(座舱显示不可用,不降级)；`[]` = 权威确认一个领域都没有。
   * 两者语义不同 —— 跟 `boards` / `goals` 同一条纪律。
   */
  areas?: AreaRecord[];
  /**
   * 目标声明(ADR 0073 建,ADR 0076 改)。
   *
  * ★ **缺省 = 该源失败**(座舱显示不可用)；`[]` = 权威确认一个目标都没有。
   * 两者语义不同 —— 跟 `boards` 同一条纪律。
   */
  goals?: GoalRecord[];
  learning: { memory: IndexEntry[]; notebook: IndexEntry[]; resources?: IndexEntry[] };
  team: {
    roster: IndexEntry[];
    /**
     * team 资源门户视图 = 私域 `team/.gen/portal.json` 的**裁剪投影**。
     *
     * 为什么可以出私域:它全是 team 的**声明**(角色职责 / 资源清单 / 绑定关系),
     * 与 ADR-0064 已放行外发的 team bundle 同类——不含记忆正文、不含对话、不含凭据。
    * 源失败时缺省,团队频道显示不可用,不回退到浅层存量。
     */
    portal?: TeamPortalRaw;
  };
  opportunity: unknown[];
}

export interface BrainRunnerNode {
  runner_id: string;
  driver: string;
  executor: string;
  hand_ref: string;
  projects: string[];
  capacity: number;
  active: number;
  health: "ok" | "degraded" | "blocked" | "unknown";
  renew_errors: number;
  last_error: string;
  last_seen: string | null;
  online: boolean;
}

export interface BrainWorkItemRecord {
  id: string;
  project_ref: string;
  title: string;
  objective: string;
  goal_refs: string[];
  success_criteria: string[];
  constraints: string[];
  labels: WorkItemLabels;
  business_status: WorkItemBusinessStatus;
  execution_state: WorkItemExecutionState;
  execution_summary: {
    total: number | null;
    done: number | null;
    running: number | null;
    blocked: number | null;
    ready: number | null;
    complete: boolean;
  };
  current_role_refs: string[] | null;
  current_hand_refs: string[] | null;
  exceptions: Array<{ kind: WorkItemExceptionKind; count: number; summary: string }>;
  context_ref: string | null;
  context_revision: string | null;
  artifact_index_ref: string | null;
  coordinator_role_ref: string | null;
  required_role_refs: string[];
  allowed_role_refs: string[];
  preferred_hand_refs: string[];
  allowed_hand_refs: string[];
  workflow_ref: string | null;
  root_card_ref: string | null;
  /** `kanban://<project>/<unit>` —— 与 Context Work Unit 一一对应的 Backlog board。 */
  board_ref?: string | null;
  execution_surface_ref: string | null;
  created_by_ref: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/** `portal.json` 的子集 —— 只取八镜头里能在公网面板上落地的那四个(目录/矩阵/花名册/体检)。 */
export interface TeamPortalRaw {
	  stats?: {
	    resources?: number;
	    roles?: number;
	    by_kind?: Record<string, number>;
	    marketplaces?: number;
	    orphans?: number;
	    thin_roles?: number;
	    pending_drafts?: number;
	  };
	  roles?: TeamRoleRaw[];
	  resources?: TeamResourceRaw[];
	  drafts?: TeamResourceDraftRaw[];
	  health?: {
    orphans?: string[];
    thin_roles?: { name: string; len: number }[];
    no_desc?: string[];
    dup_desc?: string[];
  };
}

export interface TeamResourceDraftRaw {
  draft_id: string;
  kind: string;
  status?: string;
  source?: string;
  created_at?: string | null;
  created_by?: string | null;
  project?: string | null;
  role?: string | null;
  title?: string;
  reason?: string;
  effect?: string;
  name?: string | null;
  target_scope?: string | null;
  targets?: { layer?: string; path?: string; object_ref?: string }[];
  legacy?: Record<string, unknown>;
}

export interface TeamRoleRaw {
  name: string;
  division?: string;
  hand?: string;
  project?: string;
  is_orchestrator?: boolean;
  does?: string;
  /** kind → 资源名(已经私域 selector 引擎 resolve 过 —— 前端永不复刻绑定逻辑)。 */
  resources?: Record<string, string[]>;
}

export interface TeamResourceRaw {
  name: string;
  kind?: string;
  does?: string | null;
  source?: string | null;
  labels?: Record<string, unknown>;
  consumers?: string[];
  consumers_direct?: string[];
  consumers_inherited?: string[];
  consumer_count?: number;
  health?: string[];
}

export interface DecisionItem {
  id: string;
  kind: string; // blocked | hard_gate | ...
  severity: string; // high | medium | low
  summary: string;
  evidence_ref?: string;
  action_ref?: string;
  guide?: string;
  /**
   * 2026-08-06:队列改成**跨全部活板**派生之后,条目必须自带坐标。
   * 改造前它只取单块板(`board_digest(board=None)`),ADR 0087 一活一板之后
   * 等于「手 blocked 的卡永远进不了收件箱」。
   */
  board?: string;
  card?: string;
}

/**
 * 待人项(HITL)—— **执行体无关**。形状照抄 ACP `session/request_permission`。
 *
 * 真相在 Storage Work Unit 的 Backlog Card comment,读端点是 brain 的 `work_pending`;
 * 手(`/next`)与座舱读的是**同一份**,答的是**同一个** `work_respond`。
 * 在这里另造一套渲染或另走 `agent_run_*`,就等于造了第二份实现。
 *
 * ★ **缺省 = 源不可达**;`[]` = 查过了、现在没有要你处理的。两者不许混 ——
 *   拿 `[]` 冒充"没有要你决的"是最坏的一种谎。
 */
export interface BrainPendingItem {
  request_id: string;
  /** `permission`(选一个 option)| `input`(给一段文本) */
  kind: string;
  /** 谁提的:`acp` / `hand` / 未来任意执行体。只影响答复时要不要 respond 回 live run。 */
  source: string;
  question: string;
  /** ACP `PermissionOption`:kind ∈ allow_once|allow_always|reject_once|reject_always */
  options: { optionId: string; name: string; kind: string }[];
  /** ACP ToolCall 摘要 = 「它想干什么」,人做判断的依据。 */
  tool_call?: { title?: string; kind?: string };
  card: string;
  card_title?: string;
  board: string;
  run_id?: number | string | null;
  asked_at?: string | null;
  assignee?: string | null;
}

export interface WorkCard {
  id: number;
  title: string;
  assignee?: string;
  status?: string;
}

export interface WorkPipeline {
  board?: string | null;
  cursor?: number;
  ready: WorkCard[];
  running: WorkCard[];
  blocked: WorkCard[];
  recent_events: { id: number; card: number; kind: string; created_at: string; need?: string }[];
}

export interface BrainRunRecord {
  board: string;
  card_id: number;
  run_id: number | null;
  title: string;
  assignee?: string | null;
  status: "running" | "ready" | "blocked" | "unknown";
  holder: "human" | "system" | "external" | "unknown";
  depends_on: number[];
  /** Optional until the private P4D source is deployed; projector normalizes missing to []. */
  unlocks?: number[];
  last_event: { id: number; kind: string; created_at: string | null } | null;
}

export interface BrainRecord {
  schema_version: 1;
  receipt_id: string;
  type: "answer" | "change" | "run" | "task" | "workitem";
  timestamp: string;
  actor: string;
  target_refs: string[];
  outcome: "answered" | "degraded" | "applied" | "staged" | "completed" | "accepted" | "failed" | "canceled" | "rejected";
  evidence_refs: string[];
  memory_ref?: string;
}

/**
 * 一块看板的状态(brief B5)。只出**卡 id 与时间戳** ——
 * 项目频道要的是“有几张、多久没动”,不是“谁在干什么”(那是看板自己的面)。
 */
export interface BoardState {
  running: string[];
  blocked: string[];
  ready: string[];
  /** 最老一张**仍处于 blocked** 的卡被 block 的时间。无则 null。 */
  oldest_blocked_at?: string | null;
  /** 该板最后一次事件时间 = “多久没动”的唯一信号(卡上没有时间戳)。无则 null。 */
  last_move_at?: string | null;
}

export interface HealthComponent {
  name: string;
  layer?: string;
  area?: string;
  critical: boolean;
  state: "ok" | "red" | "skip";
  detail?: string;
}

/** ADR 0068 能力原子(`infra/infra-ops/infra_view.py` 的读面,经 Brain egress 白名单裁剪)。 */
export interface InfraAtom {
  name: string;
  ref: string;
  title?: string;
  description?: string;
  category: "machine" | "hand" | "mechanism" | "hardware" | "account";
  domain?: string; // scheduling | knowledge-storage | io-access | routing | runtime-substrate
  layer?: string;
  platform?: string;
  engine?: string;
  machine_ref?: string;
  status?: "active" | "planned" | "offline" | "retired";
  modes?: ("interactive" | "headless" | "service")[];
  declared_in?: string;
  recover_how?: string;
  presence: boolean;
  health: "ok" | "red" | "skip";
  health_detail?: string;
  critical: boolean;
  freshness_hours?: number;
  /**
   * 每条断言的明细(`infra/core/expectations.yaml` + 从节点 doctor 字段派生的)。
   * `health_detail` 是**聚合后的一句话**;一个对象挂两条断言时它会被拼成长串,
   * 人看不出**哪一条红了** —— 而那正是决定去修什么的信息。
   */
  expectations?: InfraExpectation[];
  /** 这条红**会让哪些能力失能**(`backed_by` 边的反向)。 */
  impacted_capabilities?: string[];
}

/** 一条关于某个基建对象的断言。`severity` 在断言上而不在节点上 —— "红了要不要叫醒人"本来就是这条断言的属性。 */
export interface InfraExpectation {
  name: string;
  severity: "critical" | "warn";
  state: "ok" | "red" | "skip";
  detail: string;
  /** `declared` = expectations.yaml 里写的;`derived` = 从节点 doctor 字段派生的。 */
  source: "declared" | "derived";
}

/** ADR 0004/0005 + 0066 的项目身份索引。 */
export interface ProjectRecord {
  slug: string;
  board?: string;
  title?: string;
  category?: string;
  substrate?: "t0" | "t1" | "t2";
  remote: boolean;
  exposure: "private" | "public";
  /** `project/core/<slug>.yaml` 的 description —— 声明层的唯一路由面(已在 dumper 白名单里)。 */
  description?: string;
  /** 归属职能;值域复用 team/core/labels.yaml。 */
  division?: string;
  /**
   * 该项目归哪个领域(**单值**,ADR 0076)。归属唯一 —— 所以实际份额能精确算,
   * 不再需要 0073 §5.2 那个"挂 N 个目标就把权重均分"的近似。
   */
  area?: string;
  /**
   * ADR-0065 裁决 A 的落点:该项目**正在动用**的实例(cron / workflow / 手)。
   * 快照未产出时缺省 —— 项目卡就只显示看板计数,不造数据。
   */
  instances?: {
    kind: string; name: string; state: string; detail?: string;
    /** 最后一次活动时间 —— checkup 算 idle_days 的输入之一。拿不到就 null。 */
    last_active_at?: string | null;
  }[];
  /** 该项目服务哪些目标(**多对多**,ADR 0073)。声明层派生视图合进来的。 */
  goals?: string[];
}

/**
 * 一条领域声明(ADR 0076)。领域 = **永不结束的负责面**(PARA 的 Area of Responsibility),
 * 有配额、有健康标准,**没有 `done`**。与目标(有期限有验收、可完成)是两个海拔。
 *
 * `why` 与 `standard` 是领域对象的定义信息,由私域构造式白名单显式放行。
 * 当前仍处开发期,不兼容缺字段旧快照:缺失 = 源契约失败,不是可展示的 Area。
 */
export interface AreaRecord {
  slug: string;
  title: string;
  why: string;
  standard: string;
  /** 注意力配额 %。active 求和 ≈100。**只读展示** —— 任何工具不可写(Goodhart)。 */
  budget: number;
  status: "active" | "paused" | "archived";
  /**
   * 该域的**一等对象**名词(ADR 0076 裁决 C),例:`Signal` `Idea` `Opportunity`。
   * 它们是词汇不是判断,所以出境 —— 且必须出境:名字不先在 UI 里,
   * 前端就会退化成系统监控面板(`docs/design/opc-cockpit.md` §7 的教训)。
   */
  objects?: string[];
}

/**
 * 一条目标声明(ADR 0073 建,ADR 0076 改)。
 *
 * `why` 与 `success` 是目标对象的定义信息,由私域构造式白名单显式放行。
 * 当前仍处开发期,不兼容缺字段旧快照:缺失 = 源契约失败,不是可展示的 Goal。
 *
 * ★ **也没有 `budget`** —— ADR 0076 把配额搬到了 `AreaRecord`。
 */
export interface GoalRecord {
  slug: string;
  title: string;
  why: string;
  /** 属于哪个领域(**单值必填**,闭集 = `areas[].slug`)。 */
  area?: string;
  /** YYYY-Qn 或 YYYY-MM-DD。到期 = 强制复盘点。 */
  horizon?: string;
  success: string[];
  /** 领域有 `paused`,目标没有 —— 目标只会在跑 / 完成 / 放弃。 */
  status: "active" | "done" | "dropped";
}

export interface IndexEntry {
  name?: string;
  slug?: string;
  bytes?: number;
  remote?: boolean;
  [k: string]: unknown;
}
