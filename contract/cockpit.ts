/**
 * Read-model 契约(脊柱)—— 逐字落自
 * one-creator: docs/briefs/oc-cockpit-frontend-v2-spec-and-plan.md §3。
 *
 * 这是 **三条 worktree 的公共接口**(infra 域由 infra 读面填,intents 与项目 memory 由
 * team/memory 线填)。**不许在本仓擅改字段** —— 要改先回私域(创始人 / 主控 CC)对齐。
 *
 * 前端只消费 `GET /api/cockpit` 返回的 CockpitSnapshot;不写任何真相源(§0 法则 2)。
 */

export interface CockpitSnapshot {
  generated_at: string; // ISO;新鲜度"什么时候"
  refreshed_by: "dumper" | "manual"; // "谁刷的"
  sources: Record<string, { ok: boolean; detail?: string }>; // 逐源存活;任一挂只标它 ok:false
  focus: FocusFrame;
  messages: MessageItem[]; // 注意力甲板;后端已按 severity desc 预排
  projects: ProjectGroup[];
  team: TeamSummary;
  infra: InfraGroup[];
  intents: IntentStatus[];
}

export interface FocusFrame {
  mainline: string;
  weekly: string[];
  notdoing: string[];
}

export type Severity = "critical" | "high" | "info" | "ok";
export type MessageGroup = "decision" | "digest" | "workflow" | "infra" | "cost";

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
  origin?: { kind: "project" | "team" | "infra"; slug: string; label: string }; // 老家(指回)
  actions?: MessageAction[]; // approve/放行 等 → 路由控制面
}

export interface MessageAction {
  label: string;
  kind: "approve" | "unblock" | "reject" | "open";
  primary?: boolean;
  endpoint: string;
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
   * 为什么值得为此改契约(brief B5):看板此前是**整板快照**,只有恰好等于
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
  memory_ref?: Ref; // 项目 memory(team/memory 线)
}

export interface ProjectInstance {
  kind: "cron" | "workflow" | "hand" | "card";
  name: string;
  state: "running" | "blocked" | "ready" | "dead";
  detail?: string;
}

export interface TeamSummary {
  roles: number;
  divisions: { key: string; label: string; count: number }[];
  /**
   * 资源门户(one-creator `docs/design/team-portal-ui.md`)在座舱里的落地面。
   *
   * 心智铉死在那份设计里:**team = 资源管理器**——资源是一等公民,角色是消费者。
   * 故这里既给 roster(我有谁)也给 resources(我有什么本事)+ 两者的复用关系。
   * dumper 未接时为 `undefined`,团队频道降级回 `roles`/`divisions` 存量视图。
   */
  portal?: TeamPortal;
}

export interface TeamPortal {
  stats: {
    roles: number;
    resources: number;
    by_kind: { kind: string; count: number }[];
    marketplaces: number;
  };
  roster: TeamRole[];
  resources: TeamResource[];
  /** 已归一成"需要你处理"的治理项(L6 体检)——团队频道唯一的异常来源。 */
  health: TeamHealthItem[];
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
  domain?: string; // 仅"机制":调度编排/知识存储/接入IO/路由调用
  // 说明书(静态)
  layer: string;
  declared_in?: string;
  recover_how?: string;
  // 管理指标(存量)
  presence: boolean;
  health: "ok" | "red" | "skip";
  critical: boolean;
  freshness?: string;
}

export interface IntentStatus {
  id: string;
  /** 与 `intent.ts` 的 INTENT_TARGETS 同步(ADR 0071 加了 project)。 */
  target: "team" | "memory" | "project";
  label: string;
  state: "submitted" | "applied";
}
