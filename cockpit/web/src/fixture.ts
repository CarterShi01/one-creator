import type { CockpitSnapshot, InfraCapability, InfraGroup } from "./types";
import { teamPortalFixture } from "./fixture.team";

type InfraFixtureGroup = {
  category: InfraGroup["category"];
  // two relation-derived fields are optional in fixture data — the infra
  // builder fills empty-array defaults, or every one of ~50 literals would
  // need two extra noise lines
  items: (Omit<InfraCapability, "ref" | "expectations" | "impacted_capabilities">
    & Partial<Pick<InfraCapability, "expectations" | "impacted_capabilities">>)[];
};

function fixtureInfra(groups: InfraFixtureGroup[]): InfraGroup[] {
  return groups.map((group) => ({
    ...group,
    items: group.items.map((item) => ({
      // the two relation-derived fields default so ~50 literals need not each be
      // edited; the default is an empty array, and empty expectations happens
      // to mean "nobody is watching," which is true of sample data that never
      // ran a health check — a few entries below give explicit sample values
      expectations: [],
      impacted_capabilities: [],
      ...item,
      ref: `${group.category === "机器" ? "machine" : group.category === "手" ? "hand" : "infra"}://${item.name}`,
    })),
  }));
}

/**
 * The M1 fixture: real data samples, not lorem ipsum, drawn from the repo's
 * own truth sources.
 *
 * Normalization notes, left for the backend adapter, not frontend work: the
 * infra scanner emits English keys while the contract's InfraCategory is a
 * fixed enum — the mapping happens on the API side, and the frontend
 * consumes the contract shape; a presence field is a free-text note upstream
 * but a boolean in the contract, normalized the same way.
 *
 * A live cockpit API endpoint will replace this file; until then it is the
 * sole data source.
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

  // the area layer, the denominator of attention: seven entries, matching the
  // private-side areas declaration one for one.
  //
  // not trimmed down to "just enough to exercise a branch": the area count
  // is a fixed size in its own right, so seven areas means seven cards. A
  // fixture with only four would make the offline state look like this layer
  // is unfinished, when a fixed count is exactly the property it most needs
  // to make visible at a glance.
  //
  // each entry still carries its own render branch: one has an actual share
  // with high mismatch (colored mismatch); one has a null actual share
  // (uncomputable on the private side), rendered as a dash rather than zero;
  // three have zero budget with first-class objects but no backing project
  // (objects_backed: false) — a declaration landed before any project backs
  // it, exactly the gap the areas migration discipline needs to surface; one
  // is paused (the collapsed-section branch)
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
      objects_backed: false,
      goals: ["weekly-intake"],
      projects: [],
    },
  ],

  // the goal layer no longer holds budget/share. Three entries, three
  // branches: one running normally with a project attached; one with no
  // project working on it, the "goal in name only" branch; one with an
  // expired horizon, the overdue-wording branch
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
      projects: [],
      attention: { severity: "high", note: "horizon 2025-Q1 已过 —— 续期 / 改判据 / 归档,三选一" },
    },
  ],

  // the backend pre-sorts by severity descending; the frontend does not re-sort
  messages: [
    {
      id: "gate-4818",
      severity: "critical",
      group: "decision",
      summary: "卡 305「公网端点准入机制选型」触发硬门(HITL gate),等你放行",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      action_ref: { label: "座舱工具 complete / block", href: "oc-app://tool/work-execution" },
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
      evidence_ref: { label: "infra/governance/doctor.py", href: "repo://one-creator/infra/governance/doctor.py" },
      action_ref: { label: "宿主 crontab 重装", href: "repo://one-creator/oc_app/domains/infra/infrastructure/declaration_data/core/components.yaml" },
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
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_projection-cockpit" },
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
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_running-context" },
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
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_incident-admission" },
      artifact_index: null,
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
      exceptions: [], work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_unclassified-panel" }, artifact_index: null,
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
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_accepted-workflow" },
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

  // the card execution subgraph: deliberately multi-level plus one truncated
  // graph, since a truncation banner that exists only in code and is never
  // rendered proves nothing — a happy-path-only fixture proves nothing.
  // the six-column board: deliberately gives triage and todo their own
  // cards, so that if they were ever merged into ready, those columns would
  // go empty and the visual baseline would show it immediately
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
      // the done column is marked truncated, so the truncation banner is
      // actually rendered somewhere, not just present in code
      truncated: { triage: false, todo: false, ready: false, running: false, blocked: false, done: true },
      recent_events: [
        { id: 4819, card: "312", kind: "discovery", created_at: "2026-07-25T01:52:00+08:00" },
      ],
    },
    {
      // when the storage work unit and the backlog project are colocated, the
      // board's card is the exact card, so the six columns are the precise
      // answer with no subgraph approximation needed. Keeping one such case
      // in the fixture means both the precise and the approximated paths
      // actually get rendered — testing only one leaves the other never run.
      // attached to a terminal work item so it does not enter the
      // unresolved count, keeping the numbers already asserted elsewhere
      // unchanged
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

  // scheduled jobs, snapshot-layer metadata. The second job is deliberately
  // disabled with a last_error, covering both "a disabled job must still be
  // visible" and "the error has had its path stripped."
  // bodies and run history are not here — they are fetched on demand, and
  // opening detail in offline mode is expected to fail.
  // the notebook index: paths only, no bodies, since the snapshot is always
  // metadata-only
  notebook: [
    { name: "daily/2026-08-04.md" },
    { name: "knowledge/role-capability-map.md" },
    { name: "inbox/20260804-fleeting-一个想法.md" },
  ],
  memory: {
    global: [{ name: "global-notes.md", ref: "memory://global/global-notes.md", bytes: 2840 }],
    projects: [{ name: "one-creator", ref: "memory://project/one-creator", bytes: 7130 }],
    current: { name: "one-creator", ref: "memory://project/one-creator", bytes: 7130 },
  },
  desk: {
    root_ref: "desk://",
    entries: [
      { ref: "desk://projects", name: "projects", kind: "directory", size: 0 },
      { ref: "desk://inbox", name: "inbox", kind: "directory", size: 0 },
    ],
    truncated: false,
  },
  storage: {
    available: true,
    stale: false,
    generated_at: "2026-07-26T02:08:00+08:00",
    age_seconds: 120,
    ok: false,
    items: {
      object_database: { available: true, ok: true, metrics: { configured: true } },
      runtime_databases: { available: true, ok: true, metrics: { healthy: 3, total: 3 } },
      activation: { available: true, ok: true, metrics: { active: true, schema_version: 2 } },
      git_backup: { available: true, ok: true, metrics: { age_hours: 4 } },
      desk_snapshot: { available: true, ok: true, metrics: { age_hours: 7 } },
      provider_snapshot: { available: false, ok: null, metrics: {} },
      recovery_restore_drill: { available: false, ok: null, metrics: {} },
      derived_index: { available: false, ok: null, metrics: {} },
      notebook_federation: { available: false, ok: null, metrics: {} },
    },
    summary: { total: 9, healthy: 5, unhealthy: 0, unavailable: 4 },
  },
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
      // the third graph is deliberately independent from the other fixture
      // graph: once the board is split by WorkItem, the status-to-column
      // mapping is a frontend concern, and the triage/todo columns can only
      // be exercised if the graph itself carries those statuses. Not folded
      // into the shared graph, since that one is also rendered by run detail
      // and several visual baselines — adding nodes there would shift node
      // counts and break a pile of unrelated assertions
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
      evidence: [{ label: "目标声明", href: "repo://one-creator/oc_app/domains/goal/infrastructure/declaration_data/goals.yaml" }],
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

  // the grouping key is area, matching the backend builder. It used to be
  // category, which is a property, not an ownership — the frontend can still
  // switch to viewing by property as a lens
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
            "超级个体的上下文操作系统本体 —— 协议三角(REST/MCP/A2A)上的一层薄 glue,把 OC App、Hermes/Claude Code/Codex 等手、Cockpit 与中心 Storage 缝起来。glue-only:能用开源就复用,只写让流程跑通的胶水。本项目自身是 OC 的声明源与编译器所在地(oc_app/ · distribution/ · infra/ · storage/),涉及\"OS 本身怎么运转\"的活派到这里。",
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
          memory_ref: { label: "one-creator Memory", href: "memory://project/one-creator" },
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
          // null means this project's board is absent from the snapshot
          // (unknown), coexisting with a real nonzero count above and a real
          // zero below — the frontend must render all three as distinct.
          // without this case, the dash-card branch would never be exercised
          running: null,
          blocked: null,
          ready: null,
          memory_ref: { label: "monge-ai Memory", href: "memory://project/monge-ai" },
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
    // the resource portal uses real data, see fixture.team.ts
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
          platform: "windows", layer: "remote-node", declared_in: "docs/codex-onboarding-runbook.md",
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
          layer: "remote-node", declared_in: "docs/codex-onboarding-runbook.md",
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
          declared_in: "storage://provider.hermes.home/cron/jobs.json",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "host-cron-learning-heartbeat",
          domain: "调度·编排",
          layer: "host",
          declared_in: "infra/governance/learning_heartbeat.sh",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "host-cron-doctor",
          domain: "调度·编排",
          layer: "host",
          declared_in: "infra/governance/doctor.py",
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
          declared_in: "team/governance/usage/sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "n8n",
          domain: "调度·编排",
          layer: "compose",
          declared_in: "oc_app/domains/infra/infrastructure/declaration_data/core/components.yaml",
          presence: false,
          health: "skip",
          critical: false,
        },
        {
          name: "storage-catalog",
          domain: "知识·存储",
          layer: "in-container",
          declared_in: "storage/core/layout.yaml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "storage-root",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "storage/core/layout.yaml",
          presence: false,
          health: "skip",
          critical: false,
        },
        {
          name: "storage-custody",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "storage/core/layout.yaml",
          presence: true,
          health: "red",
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
          name: "memory-space",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "memory/domain.yaml",
          presence: true,
          health: "skip",
          critical: true,
        },
        {
          name: "memory-index-engine",
          domain: "知识·存储",
          layer: "host",
          declared_in: "oc_app/domains/memory/infrastructure/engine.py",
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
          declared_in: "oc_app/domains/audit/ops/records_sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "records-substrate-drift",
          domain: "知识·存储",
          layer: "host",
          declared_in: "oc_app/domains/audit/ops/records_sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "project-declaration-drift",
          domain: "知识·存储",
          layer: "host",
          declared_in: "distribution/apply/project_context.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cross-domain-audit",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "oc_app/policies/audit.py",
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
          declared_in: "cockpit/backend/http_api.py",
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
          name: "bridge-socat-browser",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "red",
          critical: false,
          impacted_capabilities: ["a-browser"],
        },
        {
          name: "bridge-socat-win",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["a-win"],
        },
        {
          name: "bridge-socat-cu",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["a-cu"],
        },
        {
          name: "l3-bridge",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "oc_app/domains/infra/infrastructure/declaration_data/core/components.yaml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["dify-canary"],
        },
        {
          name: "l3-bridge-top3",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "oc_app/domains/infra/infrastructure/declaration_data/core/components.yaml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["idea-factory-top3"],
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
          name: "oc-app",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "oc-cockpit-backend",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "hermes-studio",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "oc_app/domains/infra/infrastructure/declaration_data/core/components.yaml",
          presence: false,
          health: "skip",
          critical: false,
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

  // declaration-layer structural findings, kept separate from infra health
  // (runtime alerts). Taken from the graph-findings API's real output.
  // 实测面样例:一个自动席位在跑卡、一个人正开着的会话、一个装完就没动静的席位。
  // 第三行是这块 fixture 最要紧的一行 —— 它证明「声明了却没上报」照样占位。
  activity: {
    at: "2026-08-18T09:00:00Z",
    seats: [
      {
        node_id: "core-host:codex", kind: "runner", engine: "codex",
        title: "Codex on Core Host", hand_ref: "hand://codex-core",
        machine_ref: "machine://core-host", project: null,
        projects: ["one-creator"], capacity: 1, active: 1, health: "ok",
        freshness: "fresh", known: true, last_seen: "2026-08-18T08:59:40Z",
        age_seconds: 20, last_error: "", undeclared: false,
        doing: [{ card_ref: "card://one-creator/wi_activity/c-12", project: "one-creator",
                  state: "running", role: "dev" }],
      },
      {
        node_id: "windows-dev:claude-code:a1b2", kind: "interactive", engine: "claude-code",
        title: "Claude Code on Local Windows", hand_ref: "hand://cc-windows-dev",
        machine_ref: "machine://windows-dev", project: "monge-ai",
        projects: [], capacity: 0, active: 0, health: "ok",
        freshness: "fresh", known: true, last_seen: "2026-08-18T08:58:10Z",
        age_seconds: 110, last_error: "", undeclared: false, doing: [],
      },
      {
        node_id: null, kind: null, engine: "hermes", title: "Hermes Core Hand",
        hand_ref: "hand://hermes-core", machine_ref: "machine://core-host",
        project: null, projects: [], capacity: 0, active: 0, health: "unknown",
        freshness: "unknown", known: false, last_seen: null, age_seconds: null,
        last_error: "", undeclared: false, doing: [],
      },
    ],
    projects: [
      { project: "one-creator", sessions: 12, turns: 480,
        machines: ["core-host", "windows-dev"], last_at: "2026-08-18T08:40:00Z" },
    ],
    candidates: [
      { machine: "windows-dev", machine_ref: "machine://windows-dev",
        repo_root: "/home/founder/work/crawler-rewrite", sessions: 3, turns: 41,
        engines: ["claude-code"], first_at: "2026-08-02T10:00:00Z",
        last_at: "2026-08-17T21:30:00Z", head_line: "把这个爬虫改成异步的,现在太慢了" },
    ],
    unknown_seats: 1,
  },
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
