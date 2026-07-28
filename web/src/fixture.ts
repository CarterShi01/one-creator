import type { CockpitSnapshot } from "./types";
import { teamPortalFixture } from "./fixture.team";

/**
 * M1 fixture —— 真数据样本(非 lorem)。
 *
 * 取值来源(one-creator repo 的真相源,截至 2026-07-26):
 *   focus / messages / intents  ← dumper/fixtures/populated.json(decision_queue · work_pipeline · cost)
 *   projects                    ← team/core/labels.yaml `project` 闭集 + hermes-home/projects/<slug>
 *   team                        ← team/core/roster.yaml(37 角色,division 实际分布)
 *   infra                       ← infra/system.yaml(ADR 0068 五桶 category/domain)+ infra/ops/infra_view.py
 *
 * 口径注记(留给后端 adapter,不是前端的活):
 *   · infra_view.py 出的是英文 key(machine/hardware/agent/mechanism/account 与 scheduling/…),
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
      actual_share: null, mismatch: null, level: null, basis: "cards-only",
      status: "active",
      objects: ["Project", "WorkItem", "Decision", "Outcome"],
      objects_backed: true,
      goals: ["explain-every-layer"],
      projects: ["one-creator"],
    },
    {
      slug: "growth", title: "认知成长", budget: 30,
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
      horizon: "2026-Q4", horizon_expired: false, status: "active",
      projects: ["monge-ai", "idea-factory"],
    },
    {
      slug: "explain-every-layer", title: "能不看文档解释每一层", area: "amplifier",
      horizon: "2026-Q4", horizon_expired: false, status: "active",
      projects: [],
      attention: { severity: "info", note: "没有任何项目在做它 —— 只在嘴上的目标" },
    },
    {
      slug: "weekly-intake", title: "每周至少一条新信息被真正用上", area: "learning",
      horizon: "2025-Q1", horizon_expired: true, status: "active",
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
      evidence_ref: { label: "kanban://one-creator/305", href: "kanban://one-creator/305" },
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
      evidence_ref: { label: "kanban://one-creator/305", href: "kanban://one-creator/305" },
      action_ref: { label: "座舱工具 kanban_claim", href: "brain-mcp://kanban" },
      guide: "在看板上处理该卡;解阻后由 bridge 或座舱继续推进",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [{ label: "解阻", kind: "unblock", primary: true, endpoint: "/api/card/305" }],
    },
    {
      id: "card-309",
      severity: "high",
      group: "decision",
      summary: "卡 309「team 写入接 materialize api」被阻塞,等你裁决",
      evidence_ref: { label: "kanban://one-creator/309", href: "kanban://one-creator/309" },
      action_ref: { label: "座舱工具 kanban_claim", href: "brain-mcp://kanban" },
      guide: "在看板上处理该卡;解阻后由 bridge 或座舱继续推进",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [{ label: "解阻", kind: "unblock", primary: true, endpoint: "/api/card/309" }],
    },
    {
      id: "infra-host-cron-doctor",
      severity: "high",
      group: "infra",
      summary: "host-cron-doctor 漂移:crontab 缺 'doctor.py',巡检没在跑",
      evidence_ref: { label: "infra/ops/doctor.py", href: "repo://one-creator/infra/ops/doctor.py" },
      action_ref: { label: "宿主 crontab 重装", href: "repo://one-creator/infra/system.yaml" },
      guide: "按 system.yaml 里该条目的 recovery.how 重装 cron;doctor 恢复后本条自动消失",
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
      evidence_ref: { label: "kanban://one-creator/312", href: "kanban://one-creator/312" },
    },
  ],

  runs: [
    {
      source: { authority: "hermes-kanban", board: "one-creator", card_id: 312, run_id: 9012 },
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
        evidence: { label: "卡 312 事件 4819", href: "kanban://one-creator/312" },
      },
      evidence: [{ label: "kanban://one-creator/312", href: "kanban://one-creator/312" }],
    },
    {
      source: { authority: "hermes-kanban", board: "one-creator", card_id: 318, run_id: null },
      title: "意图白名单补 team 分支",
      state: "running",
      holder: "system",
      native_status: "ready",
      assignee: "dev",
      depends_on: [312],
      unlocks: [],
      last_event: null,
      evidence: [{ label: "kanban://one-creator/318", href: "kanban://one-creator/318" }],
    },
    {
      source: { authority: "hermes-kanban", board: "one-creator", card_id: 305, run_id: null },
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
        evidence: { label: "卡 305 事件 4817", href: "kanban://one-creator/305" },
      },
      evidence: [{ label: "kanban://one-creator/305", href: "kanban://one-creator/305" }],
    },
  ],

  records: [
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
          board: "one-creator",
          substrate: "t2",
          description:
            "超级个体的上下文操作系统本体 —— 协议三角(AG-UI/MCP/A2A)上的一层薄 glue,把 Hermes(脑)、hermes-webui(看板)、开源的手(Claude Code/Codex 等)与大脑记忆缝起来。glue-only:能用开源就复用,只写让流程跑通的胶水。本项目自身是 OC 的声明源与编译器所在地(team/ · project/ · infra/ · dumper/ · brain-mcp/),涉及\"OS 本身怎么运转\"的活派到这里。",
          attention: { severity: "critical", note: "卡 305 硬门待放行" },
          running: 2,
          blocked: 2,
          ready: 3,
          instances: [
            { kind: "cron", name: "host-cron-doctor", state: "dead", detail: "crontab 缺 doctor.py,巡检没在跑" },
            { kind: "cron", name: "host-cron-bus-sync", state: "running", detail: "sweep.py,10 分钟一轮" },
            { kind: "workflow", name: "oc-self-evolution-weekly", state: "ready" },
            { kind: "hand", name: "cc-hand", state: "running", detail: "Claude Code 在 worktree 上干活" },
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

  infra: [
    {
      category: "机器",
      items: [
        { name: "l3-host", layer: "remote-node", presence: true, health: "skip", critical: false },
        { name: "windows-vps", layer: "remote-node", presence: true, health: "skip", critical: false },
        { name: "beijing-public-host", layer: "remote-node", presence: false, health: "skip", critical: false },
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
          name: "cc-hand",
          layer: "remote-node",
          declared_in: "team/core/hands.yaml",
          presence: true,
          health: "skip",
          critical: true,
        },
        {
          name: "codex-hand",
          layer: "remote-node",
          declared_in: "team/core/hands.yaml",
          presence: false,
          health: "skip",
          critical: false,
        },
        {
          name: "playwright-mcp",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
      ],
    },
    {
      category: "机制",
      items: [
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
          name: "host-cron-learning-heartbeat",
          domain: "调度·编排",
          layer: "host",
          declared_in: "infra/ops/learning-heartbeat.sh",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "host-cron-doctor",
          domain: "调度·编排",
          layer: "host",
          declared_in: "infra/ops/doctor.py",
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
          declared_in: "brain-mcp/registry/records_sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "records-substrate-drift",
          domain: "知识·存储",
          layer: "host",
          declared_in: "brain-mcp/registry/records_sweep.py",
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
  ],

  intents: [
    { id: "it-20260725-0001", target: "team", label: "给 frontend 角色加 skill: software-development", state: "applied" },
    { id: "it-20260726-0002", target: "memory", label: "one-creator memory 追加一条:bundle 按 version 判变", state: "submitted" },
  ],
} satisfies CockpitSnapshot;

export default fixture;
