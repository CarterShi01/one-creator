import type { CockpitSnapshot, InfraCapability, InfraGroup } from "./types";
import { teamPortalFixture } from "./fixture.team";

type InfraFixtureGroup = {
  category: InfraGroup["category"];
  // 两个关系派生字段在 fixture 里**可省** —— `fixtureInfra` 补空数组缺省,
  // 否则 ~50 条字面量每条都要加两行噪音。
  items: (Omit<InfraCapability, "ref" | "expectations" | "impacted_capabilities">
    & Partial<Pick<InfraCapability, "expectations" | "impacted_capabilities">>)[];
};

function fixtureInfra(groups: InfraFixtureGroup[]): InfraGroup[] {
  return groups.map((group) => ({
    ...group,
    items: group.items.map((item) => ({
      // 两个关系派生字段给缺省,fixture 的 ~50 条字面量因此不必逐条改。
      // 缺省是**空数组**,而空 `expectations` 恰好就是"没人看着"—— 在 fixture 里
      // 那是真话:样本数据本来就没跑过体检。个别条目下面显式给了样本值。
      expectations: [],
      impacted_capabilities: [],
      ...item,
      ref: `${group.category === "机器" ? "machine" : group.category === "手" ? "hand" : "infra"}://${item.name}`,
    })),
  }));
}

/**
 * M1 fixture —— 真数据样本(非 lorem)。
 *
 * 取值来源(one-creator repo 的真相源,截至 2026-07-26):
 *   focus / messages / intents  ← dumper/fixtures/populated.json(decision_queue · work_pipeline · cost)
 *   projects                    ← team/core/labels.yaml `project` 闭集 + hermes-home/projects/<slug>
 *   team                        ← team/core/roster.yaml(37 角色,division 实际分布)
 *   infra                       ← infra/core/(Machine/Hand/Component)+ infra/infra-ops/infra_view.py
 *
 * 口径注记(留给后端 adapter,不是前端的活):
 *   · infra_view.py 出的是英文 key(machine/hand/mechanism/hardware/account 与 scheduling/…),
 *     契约 §3 的 InfraCategory 是中文枚举 —— **映射在 /api/cockpit 侧做**,前端按契约消费。
 *   · system.yaml 的 presence 是字符串备注,契约是 boolean —— 同样由 adapter 归一。
 *
 * M6 会用 `GET /api/cockpit` 替掉本文件;在那之前它是唯一数据源。
 */
export const fixture = {
  generated_at: "2026-07-26T02:10:00+08:00",
  refreshed_by: "dumper",

  sources: {
    kanban: { ok: true },
    health: { ok: true },
    team: { ok: true },
    memory: { ok: true },
    notebook: { ok: true },
    focus: { ok: true },
    usage: { ok: false, detail: "gateway_scrape 探头无产出(ADR 0059 死件);成本只剩 hermes 那一路" },
    records: { ok: true },
    workitems: { ok: true },
    tasks: { ok: true },
    task_legacy: { ok: true },
  },

  focus: {
    mainline: "OC Cockpit Phase 1 落地",
    weekly: ["oc-cockpit 前端 v2 M1–M4", "线 B 公网端点落 oc-cockpit", "infra recon 补齐硬件/账号"],
    notdoing: ["飞书推送", "秒级实时", "work 看板实时同步"],
  },

  // 领域层(ADR 0076)—— 注意力的**分母**。**七条,与私域 `goal/core/areas.yaml` 一一对应**。
  //
  // ★ 不裁成"够跑分支就行"的四条:领域数是**恒定尺寸**本身(ADR 0062 第一约束),
  //   七个域就是七张卡。fixture 只放四条会让离线态看起来像"这一层还没建完",
  //   而它恰恰是这一层最该被一眼看见的性质。
  //
  // 各自仍分担一条渲染分支:
  //   venture   —— 有实际份额 + 高错配(带色的错配)
  //   amplifier —— **actual_share: null**(私域算不出来)→ 显示「—」而不是 0
  //   network / runway / health —— **配额 0 + 有一等对象但零项目**(objects_backed: false)
  //                声明先落地、底座还没有 —— 这正是 areas.yaml 迁移纪律要看见的那个洞
  //   learning  —— status: paused(折叠区那条分支)
  areas: [
    {
      slug: "venture", title: "创业变现", budget: 50,
      why: "OC 要活下去必须有真实外部用户;没有外部用户,所有架构判断都只是自洽,不是正确。",
      standard: "每个季度至少有一条能收钱的线在往前走,且它不依赖烧钱买量。",
      actual_share: 18.2, mismatch: 31.8, level: "high", basis: "cards-only",
      status: "active",
      objects: ["Signal", "Idea", "Opportunity", "Bet", "Experiment", "Outcome"],
      objects_backed: true,
      goals: ["first-3-users"],
      projects: ["monge-ai", "idea-factory"],
      attention: { severity: "high", note: "欠投:配额 50 vs 实际 18.2(错配 31.8pt,基准 cards-only)" },
    },
    {
      slug: "amplifier", title: "放大器(OC)", budget: 0,
      why: "OC 是放大其余领域的手段,但放大器本身不能吞掉被放大的事情。",
      standard: "OC 每周至少省下比它消耗更多的时间。",
      actual_share: null, mismatch: null, level: null, basis: "cards-only",
      status: "active",
      objects: ["Project", "WorkItem", "Decision", "Outcome"],
      objects_backed: true,
      goals: ["explain-every-layer"],
      projects: ["one-creator"],
    },
    {
      slug: "growth", title: "认知成长", budget: 30,
      why: "长期复利来自在人与 Agent 协作边界上管理上下文的能力。",
      standard: "每月至少发生一次结构性认知变化。",
      actual_share: 4.1, mismatch: 25.9, level: "warn", basis: "cards-only",
      status: "active",
      objects: ["Goal", "Habit", "Reflection", "Skill"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "high", note: "占着 30% 配额却没有活目标 —— 要么给它一个目标,要么把配额让出来" },
    },
    {
      slug: "network", title: "人脉渠道", budget: 0,
      why: "渠道是这台放大器借不来也造不出的输入,只能被持续经营。",
      standard: "每月至少与关键渠道人脉有一次实质接触。",
      actual_share: 0, mismatch: 0, level: "ok", basis: "cards-only",
      status: "active",
      objects: ["Contact", "Touchpoint", "Ask"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "info", note: "声明了 Contact / Touchpoint / Ask 但没有项目在做 —— 只有名字,没有底座" },
    },
    {
      slug: "runway", title: "财务跑道", budget: 0,
      why: "跑道长度决定了还能做多少次真实实验。",
      standard: "跑道与各类敞口不越过自定阈值。",
      actual_share: 0, mismatch: 0, level: "ok", basis: "cards-only",
      status: "active",
      objects: ["Runway", "Position", "Threshold"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "info", note: "声明了 Runway / Position / Threshold 但没有项目在做 —— 只有名字,没有底座" },
    },
    {
      slug: "health", title: "健康精力", budget: 0,
      why: "一人系统里唯一不可替换的生产资料是身体与每天的精力。",
      standard: "运动、睡眠与精力维持在可持续水平。",
      actual_share: 0, mismatch: 0, level: "ok", basis: "cards-only",
      status: "active",
      objects: ["Metric", "Habit", "Checkup"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "info", note: "声明了 Metric / Habit / Checkup 但没有项目在做 —— 只有名字,没有底座" },
    },
    {
      slug: "learning", title: "信息摄入", budget: 20,
      why: "输入决定判断质量,停止摄入就是用旧地图走新路。",
      standard: "每周至少一条新信息进入 notebook,并在后续决策中被真正引用。",
      actual_share: 12.0, mismatch: 8.0, level: "ok", basis: "cards-only",
      status: "paused",
      objects: ["Source", "Note", "Digest"],
      objects_backed: true,
      goals: ["weekly-intake"],
      projects: ["notebook-manager"],
    },
  ],

  // 目标层(ADR 0073 建,0076 瘦身:**不再持有 budget/份额**)。三条各走一条分支:
  //   first-3-users     —— 正常在跑,有项目挂着
  //   explain-every-layer—— **没有项目在做** → "只在嘴上的目标"那条分支
  //   weekly-intake     —— horizon 已过期(到期措辞那条分支)
  goals: [
    {
      slug: "first-3-users", title: "拿到 3 个外部真实用户", area: "venture",
      why: "外部用户是唯一能证伪产品命题的东西。",
      horizon: "2026-Q4", horizon_expired: false, status: "active",
      success: ["OC 有 3 个外部真实用户"],
      projects: ["monge-ai", "idea-factory"],
    },
    {
      slug: "explain-every-layer", title: "能不看文档解释每一层", area: "amplifier",
      why: "能脱离文档解释设计理由,才说明这些判断真正进入了自己的认知。",
      horizon: "2026-Q4", horizon_expired: false, status: "active",
      success: ["不看文档解释 OC 每一层为什么这样设计"],
      projects: [],
      attention: { severity: "info", note: "没有任何项目在做它 —— 只在嘴上的目标" },
    },
    {
      slug: "weekly-intake", title: "每周至少一条新信息被真正用上", area: "learning",
      why: "摄入的判据不是读了多少,而是有没有改变一次决策。",
      horizon: "2025-Q1", horizon_expired: true, status: "active",
      success: ["每周至少一条新信息进入 notebook 并被后续决策引用"],
      projects: ["notebook-manager"],
      attention: { severity: "high", note: "horizon 2025-Q1 已过 —— 续期 / 改判据 / 归档,三选一" },
    },
  ],

  // 后端已按 severity desc 预排;前端不重排(§7)
  messages: [
    {
      id: "gate-4818",
      severity: "critical",
      group: "decision",
      summary: "卡 305「公网端点准入机制选型」触发硬门(HITL gate),等你放行",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      action_ref: { label: "座舱工具 kanban_complete / kanban_block", href: "brain-mcp://kanban" },
      guide: "确认门条件后放行或驳回;不放行则该卡停在原地",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [
        { label: "放行", kind: "approve", primary: true, endpoint: "/api/gate/4818" },
        { label: "驳回", kind: "reject", endpoint: "/api/gate/4818" },
      ],
    },
    {
      id: "card-305",
      severity: "high",
      group: "decision",
      summary: "卡 305「公网端点准入机制选型」被阻塞,等你裁决",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      action_ref: { label: "座舱解阻", href: "cockpit://board/unblock?board=one-creator%2Fwi_fixture_projection-cockpit&card=305" },
      guide: "在看板上处理该卡;解阻后由 lease 调度或座舱继续推进",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [{ label: "解阻", kind: "unblock", primary: true, endpoint: "/api/card/305" }],
    },
    {
      id: "card-313",
      severity: "high",
      group: "decision",
      summary: "卡 313「待分诊的上游卡」需要裁决",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_incident-admission/313", href: "kanban://one-creator/wi_fixture_incident-admission/313" },
      action_ref: { label: "座舱解阻", href: "cockpit://board/unblock?board=one-creator%2Fwi_fixture_incident-admission&card=313" },
      guide: "在看板上处理该卡;解阻后由 lease 调度或座舱继续推进",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [{ label: "解阻", kind: "unblock", primary: true, endpoint: "/api/card/313" }],
    },
    {
      id: "infra-host-cron-doctor",
      severity: "high",
      group: "infra",
      summary: "host-cron-doctor 漂移:crontab 缺 'doctor.py',巡检没在跑",
      evidence_ref: { label: "infra/infra-ops/doctor.py", href: "repo://one-creator/infra/infra-ops/doctor.py" },
      action_ref: { label: "宿主 crontab 重装", href: "repo://one-creator/infra/core/components.yaml" },
      guide: "按 Infra core 该对象的 recovery.how 重装 cron;doctor 恢复后本条自动消失",
      origin: { kind: "infra", slug: "host-cron-doctor", label: "调度·编排" },
    },
    {
      id: "cost-gateway-probe",
      severity: "info",
      group: "cost",
      summary: "gateway 成本探头无产出(ADR 0059 认定死件),成本视图只覆盖 hermes 一路",
      evidence_ref: { label: "ADR 0059", href: "repo://one-creator/docs/adr/0059" },
      guide: "要么接活探头,要么把 gateway 成本从口径里显式摘掉 —— 别让它长期半死不活",
      origin: { kind: "infra", slug: "agentgateway", label: "接入·IO" },
    },
    {
      id: "digest-20260726",
      severity: "info",
      group: "digest",
      summary: "昨日:infra 能力注册表与线 B 同步双双并入 master;oc-cockpit 前端停在 M0",
      evidence_ref: { label: "git log one-creator", href: "repo://one-creator/log" },
      guide: "前端 M1–M4 是当前关键路径",
    },
    {
      id: "workflow-4819",
      severity: "ok",
      group: "workflow",
      summary: "卡 312「dumper 接 usage 探头」有 discovery 回写,已并入证据链",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/312", href: "kanban://one-creator/wi_fixture_projection-cockpit/312" },
    },
  ],

  workitems: [
    {
      id: "wi_fixture_projection",
      title: "Cockpit 切到 WorkItem 业务投影",
      objective: "按业务改变展示 Context、整体验收与 Backlog root graph 聚合。",
      labels: {
        kind: "migration", intent: "simplify", source: "founder", impact: "high",
        urgency: "soon", risk: "medium", horizon: "this-cycle", tags: ["workitem", "cockpit"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["WorkItem 是业务主对象", "Card DAG 只作执行细节"],
      constraints: ["不恢复第二套本地执行 authority"],
      business_status: "active",
      execution_state: "blocked",
      execution_summary: { total: 4, done: 1, running: 1, blocked: 1, ready: 1, complete: true },
      current_roles: [{ label: "dev", href: "agent://dev" }, { label: "qa", href: "agent://qa" }],
      current_hands: null,
      exceptions: [{ kind: "blocked-cards", count: 1, summary: "1 Card is blocked" }],
      context: { label: "WorkItem Context", href: "work://one-creator/wi_fixture_projection-cockpit" },
      context_revision: "78cd194",
      artifact_index: { label: "Artifact Index", href: "work://one-creator/wi_fixture_projection-cockpit/artifact-index.yaml" },
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [{ label: "dev", href: "agent://dev" }, { label: "qa", href: "agent://qa" }],
      allowed_roles: [{ label: "cto", href: "agent://cto" }, { label: "dev", href: "agent://dev" }, { label: "qa", href: "agent://qa" }],
      preferred_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      allowed_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }, { label: "cc-core", href: "hand://cc-core" }],
      workflow: null,
      root_card: { label: "one-creator/wi_fixture_projection-cockpit/318", href: "kanban://one-creator/wi_fixture_projection-cockpit/318" },
      board: "one-creator/wi_fixture_projection-cockpit",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "founder", href: "principal://founder" },
      created_at: "2026-07-28T13:40:00+08:00",
      updated_at: "2026-07-31T10:06:00+08:00",
    },
    {
      id: "wi_fixture_running",
      title: "Context 编译链接入项目工作面",
      objective: "让 Project × WorkItem 成为共享 Context 的最小持久粒度。",
      labels: {
        kind: "feature", intent: "build", source: "workflow", impact: "medium",
        urgency: "normal", risk: "low", horizon: "this-cycle", tags: ["context"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["跨 Role 复用同一 Context"],
      constraints: ["执行事件留在 principal oc.db"],
      business_status: "active",
      execution_state: "running",
      execution_summary: { total: 3, done: 1, running: 1, blocked: 0, ready: 1, complete: false },
      current_roles: [{ label: "dev", href: "agent://dev" }],
      current_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      exceptions: [{ kind: "graph-truncated", count: 1, summary: "Execution counts are truncated" }],
      context: { label: "WorkItem Context", href: "work://one-creator/wi_fixture_running-context" },
      context_revision: null,
      artifact_index: null,
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [{ label: "dev", href: "agent://dev" }],
      allowed_roles: [{ label: "cto", href: "agent://cto" }, { label: "dev", href: "agent://dev" }],
      preferred_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      allowed_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      workflow: { label: "context-rollout", href: "workflow://context-rollout" },
      root_card: { label: "one-creator/wi_fixture_running-context/402", href: "kanban://one-creator/wi_fixture_running-context/402" },
      board: "one-creator/wi_fixture_running-context",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "founder", href: "principal://founder" },
      created_at: "2026-07-30T09:00:00+08:00",
      updated_at: "2026-07-31T09:30:00+08:00",
    },
    {
      id: "wi_fixture_incident",
      title: "网关准入清单缓存失效",
      objective: "网关拿不到准入清单时必须 fail-closed，并让人看得出问题在准入而不是 token。",
      labels: {
        kind: "incident", intent: "protect", source: "monitor", impact: "critical",
        urgency: "immediate", risk: "high", horizon: "today", tags: ["admission", "gateway"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["准入不可达时返回 503 而不是 401"],
      constraints: ["不缓存 admission 清单超过一次请求"],
      business_status: "active", execution_state: "running",
      execution_summary: { total: 2, done: 0, running: 1, blocked: 0, ready: 1, complete: true },
      current_roles: [{ label: "dev", href: "agent://dev" }], current_hands: null,
      exceptions: [],
      context: { label: "WorkItem Context", href: "work://one-creator/wi_fixture_incident-admission" },
      context_revision: null, artifact_index: null,
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [{ label: "dev", href: "agent://dev" }],
      allowed_roles: [{ label: "cto", href: "agent://cto" }, { label: "dev", href: "agent://dev" }],
      preferred_hands: [], allowed_hands: [], workflow: null,
      root_card: { label: "one-creator/wi_fixture_incident-admission/315", href: "kanban://one-creator/wi_fixture_incident-admission/315" },
      board: "one-creator/wi_fixture_incident-admission",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "monitor", href: "principal://monitor" },
      created_at: "2026-07-29T09:00:00+08:00", updated_at: "2026-07-29T09:12:00+08:00",
    },
    {
      id: "wi_fixture_unclassified",
      title: "Panel 语义目录巡检",
      objective: "定期核对 Panel 镜像里的 Catalog hash 与核心包一致。",
      project: { label: "one-creator", href: "project://one-creator" },
      goals: null, success: null, constraints: null,
      business_status: "active", execution_state: "running",
      execution_summary: { total: 1, done: 0, running: 1, blocked: 0, ready: 0, complete: true },
      current_roles: [{ label: "dev", href: "agent://dev" }], current_hands: null,
      exceptions: [], context: { label: "WorkItem Context", href: "work://one-creator/wi_fixture_unclassified-panel" }, context_revision: null, artifact_index: null,
      coordinator_role: null, required_roles: [], allowed_roles: [], preferred_hands: [],
      allowed_hands: [], workflow: null,
      root_card: { label: "one-creator/wi_fixture_unclassified-panel/319", href: "kanban://one-creator/wi_fixture_unclassified-panel/319" },
      board: "one-creator/wi_fixture_unclassified-panel",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: null, created_at: null, updated_at: "2026-07-27T20:00:00+08:00",
    },
    {
      id: "wi_fixture_accepted",
      title: "收口 Workflow 第二运行时",
      objective: "Workflow 只保留 Backlog DAG 模板语义。",
      labels: {
        kind: "deprecation", intent: "simplify", source: "founder", impact: "medium",
        urgency: "normal", risk: "low", horizon: "this-cycle", tags: ["workflow"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["无 Workflow 自有 checkpoint"],
      constraints: [],
      business_status: "accepted",
      execution_state: "completed",
      execution_summary: { total: 5, done: 5, running: 0, blocked: 0, ready: 0, complete: true },
      current_roles: [], current_hands: [], exceptions: [],
      context: { label: "WorkItem Context", href: "work://one-creator/wi_fixture_accepted-workflow" },
      context_revision: "78cd194",
      artifact_index: { label: "Artifact Index", href: "work://one-creator/wi_fixture_accepted-workflow/artifact-index.yaml" },
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [], allowed_roles: [{ label: "cto", href: "agent://cto" }],
      preferred_hands: [], allowed_hands: [], workflow: null,
      root_card: { label: "one-creator/wi_fixture_accepted-workflow/410", href: "kanban://one-creator/wi_fixture_accepted-workflow/410" },
      board: "one-creator/wi_fixture_accepted-workflow",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "founder", href: "principal://founder" },
      created_at: "2026-07-27T08:00:00+08:00",
      updated_at: "2026-07-30T18:00:00+08:00",
    },
  ],

  runs: [
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_projection-cockpit", card_id: 312, run_id: 9012 },
      title: "dumper 接 usage 探头",
      state: "waiting_external",
      holder: "external",
      native_status: "running",
      assignee: "dev",
      depends_on: [300],
      unlocks: [318],
      last_event: {
        id: "4819",
        kind: "discovery",
        at: "2026-07-25T01:52:00+08:00",
        summary: "发现跨界事项",
        evidence: { label: "卡 312 事件 4819", href: "kanban://one-creator/wi_fixture_projection-cockpit/312" },
      },
      evidence: [{ label: "kanban://one-creator/wi_fixture_projection-cockpit/312", href: "kanban://one-creator/wi_fixture_projection-cockpit/312" }],
    },
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_projection-cockpit", card_id: 318, run_id: null },
      title: "意图白名单补 team 分支",
      state: "running",
      holder: "system",
      native_status: "ready",
      assignee: "dev",
      depends_on: [312],
      unlocks: [],
      last_event: null,
      evidence: [{ label: "kanban://one-creator/wi_fixture_projection-cockpit/318", href: "kanban://one-creator/wi_fixture_projection-cockpit/318" }],
    },
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_running-context", card_id: 402, run_id: null },
      title: "卡多到被截断的图",
      state: "running",
      holder: "system",
      native_status: "ready",
      depends_on: [401],
      unlocks: [],
      last_event: null,
      evidence: [{ label: "kanban://one-creator/wi_fixture_running-context/402", href: "kanban://one-creator/wi_fixture_running-context/402" }],
    },
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_projection-cockpit", card_id: 305, run_id: null },
      title: "公网端点准入机制选型",
      state: "needs_human",
      holder: "human",
      native_status: "blocked",
      assignee: "architect",
      depends_on: [299],
      unlocks: [309],
      last_event: {
        id: "4817",
        kind: "blocked",
        at: "2026-07-25T01:30:00+08:00",
        summary: "被阻塞",
        evidence: { label: "卡 305 事件 4817", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      },
      evidence: [{ label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" }],
    },
  ],

  // Card 执行子图(ADR 0083)。故意造成多层 + 一张 truncated 图 ——
  // 截断横幅不能只存在于代码里而从来没被渲染过(只跑正路的验收什么都证明不了)。
  // 六列看板(ADR 0083)。故意让 triage/todo 各有卡 —— 若它们被归并进 ready,
  // 这两列会空掉,视觉基线立刻能看出来。
  boards_detail: [
    {
      board: "one-creator/wi_fixture_projection-cockpit",
      cursor: 4821,
      columns: {
        triage: [
          { id: "331", title: "新需求待分诊", assignee: null, status: "triage", run_id: null, lease: null },
        ],
        todo: [
          { id: "329", title: "排期中的清理", assignee: "dev", status: "todo", run_id: null, lease: null },
        ],
        ready: [
          { id: "318", title: "意图白名单补 team 分支", assignee: "dev", status: "ready", run_id: null, lease: null },
        ],
        running: [
          { id: "312", title: "dumper 接 usage 探头", assignee: "dev", status: "running", run_id: 9012, lease: { holder: "dev/cc-core", expires_in_s: 120 } },
        ],
        blocked: [
          { id: "305", title: "公网端点准入机制选型", assignee: "architect", status: "blocked", run_id: null, lease: null },
        ],
        done: [
          { id: "299", title: "跨域主路选型", assignee: "architect", status: "done", run_id: null, lease: null },
        ],
      },
      // done 列标为已截断 —— 截断横幅不能只存在于代码里而从没被渲染过。
      truncated: { triage: false, todo: false, ready: false, running: false, blocked: false, done: true },
      recent_events: [
        { id: 4819, card: "312", kind: "discovery", created_at: "2026-07-25T01:52:00+08:00" },
      ],
    },
    {
      // Storage Work Unit 与 Backlog project 同址 ⇒ 板上的卡**就是**这个活的卡,
      //   六列即精确答案,不走子图近似。留一块在 fixture 里,「精确 vs 近似」两条路
      //   才都被渲染过 —— 只测一条等于另一条从没跑过。
      //   挂在终态的 wi_fixture_accepted 上:它不进「未收束」计数,
      //   于是 contracts.spec 已断言的那几个数字一个都不用改。
      board: "one-creator/wi_fixture_accepted-workflow",
      cursor: 4830,
      columns: {
        triage: [],
        todo: [],
        ready: [],
        running: [],
        blocked: [],
        done: [
          { id: "410", title: "收口 Workflow 第二运行时", assignee: "dev", status: "done", run_id: null, lease: null },
          { id: "409", title: "补 workflow 回归用例", assignee: "qa", status: "done", run_id: null, lease: null },
        ],
      },
      truncated: { triage: false, todo: false, ready: false, running: false, blocked: false, done: false },
      recent_events: [],
    },
  ],

  // 定时任务(快照层 metadata)。第二个 job 刻意 disabled + 带 last_error,
  // 覆盖「关掉的 job 仍要被看见」与「错误已剥路径」两条。
  // 正文与运行历史不在这里 —— 它们是按需拉的,离线模式下点开详情会失败,这是预期的。
  // 笔记索引(ADR 0090)。只放路径,**没有正文** —— 快照恒 metadata-only。
  notebook: [
    { name: "daily/2026-08-04.md" },
    { name: "knowledge/role-capability-map.md" },
    { name: "inbox/20260804-fleeting-一个想法.md" },
  ],
  cron: [
    {
      id: "reflect-daily", name: "每日反刍", schedule: "0 3 * * *",
      schedule_display: "每天 03:00", enabled: true, state: "idle",
      next_run_at: "2026-08-02T03:00:00+08:00", last_run_at: "2026-08-01T03:00:00+08:00",
      last_status: "ok", last_error: null, profile: "dev", model: "tc-code",
      provider: "lkeap", skills: ["reflect"], deliver: "lark", repeat: true,
      no_agent: false, has_prompt: true, has_script: false,
    },
    {
      id: "notebook-backup", name: "笔记备份", schedule: "30 4 * * *",
      schedule_display: "每天 04:30", enabled: false, state: "disabled",
      next_run_at: null, last_run_at: "2026-07-28T04:30:00+08:00",
      last_status: "failed", last_error: "rsync exited 23", profile: null,
      model: null, provider: null, skills: [], deliver: null, repeat: true,
      no_agent: true, has_prompt: false, has_script: true,
    },
  ],
  board_graphs: [
    {
      board: "one-creator/wi_fixture_projection-cockpit",
      root_id: "318",
      cards: [
        { id: "318", title: "意图白名单补 team 分支", assignee: "dev", status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "312", title: "dumper 接 usage 探头", assignee: "dev", status: "running", run_id: 9012, lease: { holder: "dev/cc-core", expires_in_s: 120 }, depth: 1 },
        { id: "305", title: "公网端点准入机制选型", assignee: "architect", status: "blocked", run_id: null, lease: null, depth: 1 },
        { id: "299", title: "跨域主路选型", assignee: "architect", status: "done", run_id: null, lease: null, depth: 2 },
      ],
      links: [
        { parent: "312", child: "318" },
        { parent: "305", child: "318" },
        { parent: "299", child: "305" },
      ],
      truncated: false,
    },
    {
      // 第三张图**刻意独立于 318**:看板按 WorkItem 切分后,状态→列的映射由前端
      // `boardFromGraph` 做,而 triage / todo 两列**只有图里带这两个状态才验得到**。
      // 不塞进 318 —— 那张图同时被「运行详情」与多条视觉基线渲染,往里加节点会连带
      // 改掉一堆与本守卫无关的断言(实测:子图节点数 4→6,五条基线全红)。
      board: "one-creator/wi_fixture_incident-admission",
      root_id: "315",
      cards: [
        { id: "315", title: "缓存失效根因定位", assignee: "dev", status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "313", title: "待分诊的上游卡", assignee: null, status: "triage", run_id: null, lease: null, depth: 1 },
        { id: "314", title: "排期中的上游卡", assignee: "dev", status: "todo", run_id: null, lease: null, depth: 1 },
      ],
      links: [
        { parent: "313", child: "315" },
        { parent: "314", child: "315" },
      ],
      truncated: false,
    },
    {
      board: "one-creator/wi_fixture_running-context",
      root_id: "402",
      cards: [
        { id: "402", title: "卡多到被截断的图", assignee: null, status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "401", title: "上游一", assignee: "dev", status: "done", run_id: null, lease: null, depth: 1 },
      ],
      links: [{ parent: "401", child: "402" }],
      truncated: true,
    },
  ],

  records: [
    {
      receipt_id: "workitem:wi_fixture_accepted:accepted",
      type: "workitem",
      at: "2026-07-30T18:00:00+08:00",
      actor: "principal://founder",
      outcome: "accepted",
      targets: [
        { label: "workitem://one-creator/wi_fixture_accepted", href: "workitem://one-creator/wi_fixture_accepted" },
        { label: "project://one-creator", href: "project://one-creator" },
      ],
      evidence: [
        { label: "artifact://wi_fixture_accepted/release", href: "artifact://wi_fixture_accepted/release" },
        { label: "Artifact Index", href: "work://one-creator/wi_fixture_accepted-workflow/artifact-index.yaml" },
      ],
    },
    {
      receipt_id: "run:one-creator:9010",
      type: "run",
      at: "2026-07-28T09:50:00+08:00",
      actor: "dev",
      outcome: "completed",
      targets: [{ label: "project://one-creator", href: "project://one-creator" }],
      evidence: [{ label: "kanban://one-creator/322#run-9010", href: "kanban://one-creator/322#run-9010" }],
    },
    {
      receipt_id: "cmd-20260728-002",
      type: "change",
      at: "2026-07-28T09:45:00+08:00",
      actor: "cockpit",
      outcome: "applied",
      targets: [{ label: "goal://first-3-users", href: "goal://first-3-users" }],
      evidence: [{ label: "目标声明", href: "repo://one-creator/goal/core/goals.yaml" }],
    },
    {
      receipt_id: "ask-20260728-001",
      type: "answer",
      at: "2026-07-28T09:40:00+08:00",
      actor: "cockpit",
      outcome: "answered",
      targets: [{ label: "cockpit://inbox", href: "cockpit://inbox" }],
      evidence: [{ label: "snapshot://2026-07-28T09:39:58+08:00", href: "snapshot://2026-07-28T09:39:58+08:00" }],
    },
  ],

  // ★ 分组键 = **领域**(ADR 0076),与后端 `buildProjects` 一致。
  //   以前是 `category` —— 那是属性不是归属。前端仍可切回按性质看(镜头)。
  projects: [
    {
      key: "amplifier",
      label: "放大器(OC)",
      projects: [
        {
          slug: "one-creator",
          title: "One-Creator",
          category: "os",
          area: "amplifier",
          goals: ["explain-every-layer"],
          division: "engineering",
          exposure: "public",
          board: "one-creator/wi_fixture_projection-cockpit",
          substrate: "t2",
          description:
            "超级个体的上下文操作系统本体 —— 协议三角(AG-UI/MCP/A2A)上的一层薄 glue,把 Brain 控制中心、Hermes/Claude Code/Codex 等手、Cockpit 与中心 Storage 缝起来。glue-only:能用开源就复用,只写让流程跑通的胶水。本项目自身是 OC 的声明源与编译器所在地(team/ · project/ · infra/ · storage/ · brain-mcp/),涉及\"OS 本身怎么运转\"的活派到这里。",
          attention: { severity: "critical", note: "卡 305 硬门待放行" },
          running: 2,
          blocked: 2,
          ready: 3,
          instances: [
            { kind: "cron", name: "host-cron-doctor", state: "dead", detail: "crontab 缺 doctor.py,巡检没在跑" },
            { kind: "cron", name: "host-cron-bus-sync", state: "running", detail: "sweep.py,10 分钟一轮" },
            { kind: "workflow", name: "oc-self-evolution-weekly", state: "ready" },
            { kind: "hand", name: "cc-core", state: "running", detail: "Claude Code 在 worktree 上干活" },
          ],
          memory_ref: { label: "projects/one-creator/memory.md", href: "memory://one-creator" },
        },
      ],
    },
    {
      key: "learning",
      label: "信息摄入",
      projects: [
        {
          slug: "notebook-manager",
          title: "Notebook Manager",
          category: "knowledge",
          area: "learning",
          goals: ["weekly-intake"],
          division: "knowledge",
          exposure: "public",
          board: "notebook-manager",
          substrate: "t2",
          description:
            "个人知识库本体及其管理机制 —— 独立 repo,物理住 one-creator/notebook、容器内挂 /notebook,SilverBullet 承载,host cron notebook-backup.sh 双向同步。与大脑记忆的分工:hermes-home/memories 是有界精选的索引,这里是无界的知识正文 —— 大脑只放指针,详情在这。知识沉淀、笔记结构、导入、备份恢复的活派到这里。",
          running: 0,
          blocked: 0,
          ready: 0,
          instances: [
            { kind: "cron", name: "host-cron-notebook-backup", state: "running", detail: "notebook-backup.sh 双向同步" },
          ],
        },
      ],
    },
    {
      key: "venture",
      label: "创业变现",
      projects: [
        {
          slug: "monge-ai",
          title: "Monge AI",
          category: "venture",
          area: "venture",
          goals: ["first-3-users"],
          division: "product",
          exposure: "public",
          board: "monge-ai",
          substrate: "t2",
          description:
            "传统蒙古文方向的 AI 产品(创业线)—— 传统蒙文 ≠ 西里尔,服务端按传统蒙文竖排渲染;多供应商调用、不自训模型;不碰密钥,落地走 worktree。它是 OC 最早的多角色实战场景(1 orchestrator + N worker via 看板的原型)。合规是高压区:民族语言内容监管 · 微信内容安全 · 个人语音数据 · ICP/小程序备案 —— 一律 HITL + 专业 SaaS,不做 agent。",
          // ★ null = 该项目的看板不在快照里(**不知道**),与上面 one-creator 的真数字、
          //   以及下面 idea-factory 的真 0 三者并存 —— 前端必须把它们渲染成三种不同的东西。
          //   没有这条样例,"卡 —" 那条分支就永远没人走过(brief B5 §8 F)。
          running: null,
          blocked: null,
          ready: null,
          memory_ref: { label: "projects/monge-ai/memory.md", href: "memory://monge-ai" },
        },
        {
          slug: "idea-factory",
          title: "Idea Factory",
          category: "lab",
          area: "venture",
          goals: ["first-3-users"],
          division: "strategy",
          exposure: "public",
          board: "idea-factory",
          substrate: "t1",
          description:
            "机会雷达 —— 跑在北京暴露机上,每天产出 top-3 机会线索,经 DMZ 消毒代理进大脑,再由 workflow idea-top3-to-cto 落成 cto 卡。跨信任域入站,公网绝不直投真相源,消毒链路是它的固有形状。创始人人设/人际的源数据也在这里。机会发现、线索评估、战略取舍的活派到这里。",
          attention: { severity: "high", note: "北京侧生成 cron 已停,top-3 停在 2026-06-15 的陈数据" },
          running: 0,
          blocked: 0,
          ready: 0,
          instances: [
            { kind: "cron", name: "beijing-top3-gen", state: "dead", detail: "北京侧生成 cron 已停,产出是陈数据" },
            { kind: "workflow", name: "idea-top3-to-cto", state: "blocked", detail: "上游是陈数据,跑了只会反复建噪音卡" },
          ],
        },
      ],
    },
  ],

  team: {
    roles: 37,
    divisions: [
      { key: "engineering", label: "工程", count: 9 },
      { key: "meta", label: "治理·大脑独占", count: 7 },
      { key: "gtm-marketing", label: "市场", count: 5 },
      { key: "leadership", label: "决策层", count: 4 },
      { key: "knowledge", label: "知识", count: 3 },
      { key: "ops-support", label: "运营支持", count: 2 },
      { key: "data", label: "数据", count: 1 },
      { key: "design", label: "设计", count: 1 },
      { key: "domain", label: "业务领域", count: 1 },
      { key: "gtm-sales", label: "销售", count: 1 },
      { key: "ops-finance", label: "财务", count: 1 },
      { key: "product", label: "产品", count: 1 },
      { key: "strategy", label: "战略", count: 1 },
    ],
    // 资源门户(team-portal-ui.md)——真数据,见 fixture.team.ts
    portal: teamPortalFixture,
  },

  infra: fixtureInfra([
    {
      category: "机器",
      items: [
        {
          name: "core-host", title: "Core Ubuntu Host",
          description: "OC 私域大脑与主容器栈所在的核心 Ubuntu 节点。",
          platform: "linux", layer: "host", declared_in: "docker-compose.yml",
          presence: true, health: "ok", critical: true,
          expectations: [{ name: "core-host-check", severity: "critical" as const,
                           state: "ok" as const, detail: "`docker info` rc=0",
                           source: "derived" as const }],
        },
        {
          name: "windows-dev", title: "Local Windows Development Machine",
          description: "本地非暴露 Windows 开发机，承载 VS Code 与可写 git 开发工作流。",
          platform: "windows", layer: "remote-node", declared_in: "CLAUDE.md",
          presence: true, health: "skip", critical: false,
        },
        {
          name: "windows-vps", title: "Windows Server VPS",
          description: "暴露执行机；只读拉取仓库并承载 Windows 专属执行与登录态。",
          platform: "windows", layer: "remote-node", declared_in: "docs/windows-vps-build-runbook.md",
          presence: true, health: "skip", critical: false,
        },
        {
          name: "l3-host", title: "L3 DMZ Host",
          description: "承载 Dify 与代理等隔离服务的 L3 跨机节点。",
          platform: "linux", layer: "remote-node", declared_in: "docs/l3-host-tailnet-onboarding-runbook.md",
          presence: true, health: "skip", critical: false,
        },
        {
          name: "beijing-public-host", title: "Beijing Public Gateway Host",
          description: "OC Cockpit 与公网 Gateway 所在的北京公网节点。",
          platform: "linux", layer: "remote-node", declared_in: "docs/tunnel-gateway-deployment-runbook.md",
          presence: true, health: "skip", critical: false,
        },
      ],
    },
    {
      category: "硬件",
      items: [
        {
          name: "ticnote-recorder",
          layer: "host",
          declared_in: "team/core/skills/ticnote-api.md",
          presence: false,
          health: "skip",
          critical: false,
        },
      ],
    },
    {
      category: "手",
      items: [
        {
          name: "hermes-core", title: "Hermes Core Hand",
          description: "核心机 hermes-agent 内的常驻脑侧执行席位。",
          engine: "hermes", machine_ref: "machine://core-host", status: "active", modes: ["service", "headless"],
          layer: "host", declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "cc-core", title: "Claude Code on Core Host",
          description: "核心 Ubuntu 节点 hermes-agent 容器中的 Claude Code 执行席位。",
          engine: "claude-code", machine_ref: "machine://core-host", status: "active", modes: ["interactive", "headless"],
          layer: "host", declared_in: "infra/build/hermes-agent/Dockerfile",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "codex-windows-dev", title: "Codex on Local Windows Development Machine",
          description: "本地非暴露 Windows 开发机上的 Codex 执行席位，拥有开发仓库写权限。",
          engine: "codex", machine_ref: "machine://windows-dev", status: "active", modes: ["interactive"],
          layer: "remote-node", declared_in: "CLAUDE.md",
          presence: true,
          health: "skip",
          critical: false,
        },
        {
          name: "codex-windows-vps", title: "Codex on Windows Server VPS",
          description: "暴露 Windows Server VPS 上的只读执行席位，不持有仓库 push 权限。",
          engine: "codex", machine_ref: "machine://windows-vps", status: "active", modes: ["interactive"],
          layer: "remote-node", declared_in: "docs/windows-vps-build-runbook.md",
          presence: true,
          health: "skip",
          critical: false,
        },
      ],
    },
    {
      category: "机制",
      items: [
        {
          name: "playwright-mcp",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "hermes-native-cron",
          domain: "调度·编排",
          layer: "in-container",
          declared_in: "hermes-home/cron/jobs.json",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "hermes-cron-run-records",
          domain: "调度·编排",
          layer: "in-container",
          declared_in: "brain-mcp/bridge/housekeeping/housekeeping_tick.py + hermes-home/cron/jobs.json",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "host-cron-learning-heartbeat",
          domain: "调度·编排",
          layer: "host",
          declared_in: "infra/infra-ops/learning-heartbeat.sh",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "host-cron-doctor",
          domain: "调度·编排",
          layer: "host",
          declared_in: "infra/infra-ops/doctor.py",
          presence: true,
          health: "red",
          critical: false,
        },
        {
          name: "host-cron-notebook-backup",
          domain: "调度·编排",
          layer: "host",
          declared_in: "external/notebook/notebook-backup.sh",
          presence: true,
          health: "ok",
          critical: false,
          freshness: "3.2h 前",
        },
        {
          name: "usage-sweep",
          domain: "调度·编排",
          layer: "host",
          declared_in: "team/team-ops/usage/sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "hermes-home",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "hermes-home",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "kanban-db",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "hermes-home/kanban.db",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "notebook",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "notebook",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "silverbullet",
          domain: "知识·存储",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "hermes-webui",
          domain: "知识·存储",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "records-sweep",
          domain: "知识·存储",
          layer: "host",
          declared_in: "brain-mcp/offline/housekeeping/records_sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "records-substrate-drift",
          domain: "知识·存储",
          layer: "host",
          declared_in: "brain-mcp/offline/housekeeping/records_sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "project-declaration-drift",
          domain: "知识·存储",
          layer: "host",
          declared_in: "project/materialize/compile/apply.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cross-domain-audit",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "brain-mcp/kernel/boundary/audit.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "lark-mcp",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "agentgateway",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "external/gateway/agentgateway/docker-compose.agentgateway.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "otel-ingest",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cockpit-data-endpoint",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "brain-mcp/app/http/cockpit_routes.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "derper",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "infra/compose/docker-compose.derper.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "happy-relay",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "infra/compose/docker-compose.happy.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "nginx",
          domain: "接入·IO",
          layer: "host",
          declared_in: "infra/deploy/nginx",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cli-proxy-api",
          domain: "路由·调用",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "docker-daemon",
          domain: "运行时基底",
          layer: "host",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "hermes-agent",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "hermes-kanban",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "infra/core/components.yaml",
          presence: true,
          health: "skip",
          critical: false,
        },
        {
          name: "brain-mcp",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "brain-mcp-orchestrator",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "gateway-default",
          domain: "运行时基底",
          layer: "in-container",
          presence: true,
          health: "ok",
          critical: true,
        },
      ],
    },
    {
      category: "账号",
      items: [
        {
          name: "router-config",
          layer: "data-store",
          declared_in: "external/router/cli-proxy-api/config.yaml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "lark-credentials",
          layer: "data-store",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "skip",
          critical: false,
        },
        {
          name: "model-provider-quota",
          layer: "data-store",
          presence: false,
          health: "skip",
          critical: false,
        },
      ],
    },
  ]),

  // 声明层的结构性问题 —— 与 infra[].health(运行时的红)分开。
  // 取自 `infra/api.py::graph_findings()` 的真实输出(截至 2026-08-11)。
  infraFindings: [
    "declared_by 指向仓内不存在、且未被 gitignore 的路径:infra://notebook → notebook",
    "能力 dify-canary 是 transport:http 但落不到任何 infra 对象",
    "infra://hermes-cron-run-records 的 declared_in 装了 2 条路径,应是 2 条 declared_by 边",
  ],

  intents: [
    { id: "it-20260725-0001", target: "team", label: "给 frontend 角色加 skill: software-development", state: "applied" },
    { id: "it-20260726-0002", target: "memory", label: "one-creator memory 追加一条:bundle 按 version 判变", state: "submitted" },
  ],
} satisfies CockpitSnapshot;

export default fixture;
