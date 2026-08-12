import type {
  AreaCard,
  CockpitSnapshot,
  GoalCard,
  InfraCapability,
  InfraCategory,
  InfraGroup,
  MessageAction,
  MessageItem,
  ProjectCard,
  ProjectGroup,
  ProjectInstance,
  Ref,
  Severity,
  TeamHealthItem,
	  TeamPortal,
	  TeamResourceDraft,
	  TeamRole,
  TeamResource,
  TeamSummary,
} from "../../contract/cockpit.js";
import type { RunProjection, RunState } from "../../contract/run.js";
import type { RecordProjection } from "../../contract/receipt.js";
import type {
  AreaRecord,
  BrainPendingItem,
  BrainSnapshot,
  DecisionItem,
  HealthComponent,
  InfraAtom,
  ProjectRecord,
  IndexEntry,
} from "../../contract/snapshot.js";
import type { Intent } from "../../contract/intent.js";
import { buildBoardGraphs, buildBoards, buildCronJobs } from "./board.js";
import { buildWorkItems } from "./work-items.js";

/**
 * 投影层 —— 私域快照(按真相源组织)→ read-model(按创始人注意力组织)。
 *
 * 这一步就是"上下文编译":同一批事实,裁到**接收者(创始人)的吸收上限**、且意图最显著。
 * 恒定尺寸法则由前端守(§7),这里只负责:口径归一 + 按 severity 预排 + 只投影不造数据。
 *
 * **不造数据**:快照缺的字段一律留空/省略,由前端走空态(§6)。绝不猜、绝不填假值。
 */

// ── 口径映射:infra_view 出英文 key,契约 §3 是中文枚举 ──────────────────────
const CATEGORY_LABEL: Record<string, InfraCategory> = {
  machine: "机器",
  hand: "手",
  hardware: "硬件",
  mechanism: "机制",
  account: "账号",
};

const CATEGORY_ORDER: InfraCategory[] = ["机器", "手", "机制", "硬件", "账号"];

const DOMAIN_LABEL: Record<string, string> = {
  scheduling: "调度·编排",
  "knowledge-storage": "知识·存储",
  "io-access": "接入·IO",
  routing: "路由·调用",
  "runtime-substrate": "运行时基底",
};

const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };

// ── 私域路径兜底消毒 ─────────────────────────────────────────────────────────
//
// **主修在私域**(`dumper/whitelist.py:error_text()`),这里是**最后一道兜底**。
//
// 为什么值得多这一道:同型泄漏已经复发过一次。第一次是 `sources[].error` 把宿主绝对路径
// 带出私域、当场从源头修掉;2026-07-26 冒烟又抓到同一处再次泄漏
// (`FileNotFoundError: 记忆根不存在:/home/<user>/workspace/…/hermes-home/memories`)。
// 一次是疏忽,两次就说明「靠上游每个新字段都记得消毒」这个假设不成立 ——
// 而这一层是内容离开本机、进入浏览器**和 LLM 请求体**之前的最后一个可控点。
//
// 兜底不替代主修:上游仍要修,否则脏数据照样躺在公网 bus 上(bus 本身就在公网)。
// 这里只保证「即便躺着,也不会被这台机再转发一次」。
//
// 保留末两段而不是整段抹掉:创始人还得看懂是哪个目录出的事(带宽第一,别把信号也消毒掉)。
const PRIVATE_PATH = /(?:\/home\/[^\s"'，。;:]+|\/root\/[^\s"'，。;:]+|[A-Za-z]:\\Users\\[^\s"'，。;:]+)/g;

function redactPaths(s: string): string {
  return s.replace(PRIVATE_PATH, (m) => {
    const parts = m.split(/[/\\]/).filter(Boolean);
    return `…/${parts.slice(-2).join("/")}`;
  });
}

/** 对 read-model 做一次递归兜底消毒。快照只有 10KB 量级,整棵走一遍的代价可以忽略。 */
function redact<T>(value: T): T {
  if (typeof value === "string") return redactPaths(value) as T;
  if (Array.isArray(value)) return value.map(redact) as T;
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, redact(v)])) as T;
  }
  return value;
}

export function project(snap: BrainSnapshot, pending: Intent[] = []): CockpitSnapshot {
  const messages = buildMessages(snap);
  const goals = buildGoals(snap, messages);
  const areas = buildAreas(snap, messages, goals);

  return redact({
    generated_at: snap.generated_at,
    refreshed_by: snap.generator?.includes("dumper") ? "dumper" : "manual",
    sources: Object.fromEntries(
      Object.entries(snap.sources ?? {}).map(([k, v]) => [
        k,
        v.error ? { ok: v.ok, detail: v.error } : { ok: v.ok },
      ]),
    ),
    focus: buildFocus(snap, areas, goals),
    messages,
    workitems: buildWorkItems(snap),
    runs: buildRuns(snap),
    runners: Array.isArray(snap.runners) ? snap.runners : null,
    records: buildRecords(snap),
    board_graphs: buildBoardGraphs(snap),
    boards_detail: buildBoards(snap),
    // notebook 索引直透(ADR 0090)。**不可达 ≠ 空** —— 与 notebookInbox() 同一条纪律:
    // 拿 [] 冒充"查过了没有"是在编事实,故非数组一律 null。
    notebook: Array.isArray(snap.learning?.notebook) ? snap.learning.notebook : null,
    cron: buildCronJobs(snap),
    areas,
    goals,
    projects: buildProjects(snap, messages),
    team: buildTeam(snap),
    infra: buildInfra(snap),
    // 声明层的结构性问题 —— 与 `infra[].health`(运行时的红)分开投,不合并。
    infraFindings: snap.infra?.findings ?? [],
    intents: buildIntents(snap, pending),
  });
}

export function buildRecords(snap: BrainSnapshot): RecordProjection[] | null {
  if (snap.records == null) return null;
  return snap.records.map((raw) => ({
    receipt_id: raw.receipt_id,
    type: raw.type,
    at: raw.timestamp,
    actor: raw.actor,
    outcome: raw.outcome,
    targets: raw.target_refs.map(asRef),
    evidence: raw.evidence_refs.map(asRef),
    ...(raw.memory_ref ? { memory: asRef(raw.memory_ref) } : {}),
  }));
}

const RUN_EVENT_LABEL: Record<string, string> = {
  status: "状态更新",
  completed: "已完成",
  done: "已完成",
  blocked: "被阻塞",
  fail: "执行失败",
  discovery: "发现跨界事项",
  signal: "手已回报",
};

export function buildRuns(snap: BrainSnapshot): RunProjection[] | null {
  if (snap.runs == null) return null;

  return snap.runs.map((raw) => {
    const state: RunState = raw.status === "blocked"
      ? "needs_human"
      : raw.status === "running" && raw.holder === "external"
        ? "waiting_external"
        : raw.status === "running" || raw.status === "ready"
          ? "running"
          : "unknown";
    const href = `kanban://${raw.board}/${raw.card_id}`;
    return {
      source: {
        authority: "backlog",
        card_id: raw.card_id,
        run_id: raw.run_id,
        board: raw.board,
      },
      title: raw.title,
      state,
      holder: raw.holder,
      native_status: raw.status,
      ...(raw.assignee ? { assignee: raw.assignee } : {}),
      depends_on: raw.depends_on,
      unlocks: raw.unlocks ?? [],
      last_event: raw.last_event
        ? {
            id: String(raw.last_event.id),
            kind: raw.last_event.kind,
            at: raw.last_event.created_at,
            summary: RUN_EVENT_LABEL[raw.last_event.kind] ?? raw.last_event.kind,
            evidence: { label: `卡 ${raw.card_id} 事件 ${raw.last_event.id}`, href },
          }
        : null,
      evidence: [{ label: `kanban://${raw.board}/${raw.card_id}`, href }],
    };
  });
}

// ── 目标频道(ADR 0073 第五频道 · ADR 0076 拆成两个海拔)────────────────────────────────

/** horizon 是否已过。YYYY-Qn 或 YYYY-MM-DD;解析不了 → false(**不误报**)。 */
export function horizonExpired(h: string | undefined, today = new Date()): boolean {
  if (!h) return false;
  const d = today.toISOString().slice(0, 10);
  const q = /^(\d{4})-Q([1-4])$/.exec(h);
  if (q) {
    const end = { "1": "-03-31", "2": "-06-30", "3": "-09-30", "4": "-12-31" }[q[2]]!;
    return d > q[1] + end;
  }
  return /^\d{4}-\d{2}-\d{2}$/.test(h) ? d > h : false;
}

/**
 * 领域卡投影(ADR 0076 —— 注意力的**分母**)。
 *
 * ★ `actual_share` / `mismatch` / `level` / `basis` **一律由私域算好放进快照**,
 * 这里不重算。理由:阈值(15/30)与权重(α/β)住在私域 `thresholds.yaml`,
 * 在前端复制一份就是第二处真相,调阈值时必然漂。
 * 私域没给 → 全 `null`,前端显示「—」——**这是正确显示,不是缺陷**。
 *
 * ★ `objects_backed` 是**这层唯一自己算的东西**,而且刻意如此:它不是指标,
 * 是一个**结构事实**(这个域声明了一等对象,但一个活项目都没有)。算它只需要
 * 快照里已有的两个键,不需要任何私域阈值 —— 没有第二真相源的风险。
 */
export function buildAreas(
  snap: BrainSnapshot,
  messages: MessageItem[],
  goals: GoalCard[],
): AreaCard[] {
  const recs = snap.areas;
  if (!recs) {
    if (snap.sources?.areas?.ok) throw new Error("Area 源自报 ok 但缺少顶层 areas");
    return [];
  }

  const projects = snap.projects ?? [];

  return recs.map((a) => {
    const mine = projects.filter((p) => p.area === a.slug).map((p) => p.slug);
    const myGoals = goals.filter((g) => g.area === a.slug);
    const objects = a.objects ?? [];

    // 一等对象"有没有底座" = 该域下有没有项目在实现它。
    // 没声明对象的域不算 gap(它还没到那一步),所以默认 true。
    const objectsBacked = objects.length === 0 || mine.length > 0;

    // attention 三个来源取最高:① messages 反推 ② 该域下有过期目标 ③ 名字空转
    const related = messages.filter((m) => m.evidence_ref.href.includes(`/area/${a.slug}/`));
    const worst = related.reduce<MessageItem | null>(
      (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
      null,
    );
    const local = localAreaGap(a, myGoals, mine, objectsBacked);
    const attention =
      worst && (!local || RANK[worst.severity] >= RANK[local.severity])
        ? { severity: worst.severity, note: worst.summary }
        : local;

    return {
      slug: a.slug,
      title: a.title,
      why: requiredText(a.why, `area:${a.slug}.why`),
      standard: requiredText(a.standard, `area:${a.slug}.standard`),
      budget: a.budget,
      actual_share: null,
      mismatch: null,
      level: null,
      basis: null,
      status: a.status,
      objects,
      objects_backed: objectsBacked,
      goals: myGoals.map((g) => g.slug),
      projects: mine,
      ...(attention ? { attention } : {}),
    };
  });
}

/**
 * 领域层**本地可判的 gap** —— 不依赖快照的任何计算字段,只看声明与今天。
 *
 * 为什么要有它:即使 messages 通路与私域份额计算都没接上,这几种缺口也必须能浮出来。
 * 它们全是**结构性缺口**(声明了但没落点),不是指标 —— 所以在这层算不违反
 * "份额一律私域算"那条纪律。
 */
function localAreaGap(
  a: AreaRecord,
  myGoals: GoalCard[],
  projects: string[],
  objectsBacked: boolean,
): { severity: Severity; note: string } | undefined {
  if (a.status !== "active") return undefined;
  const expired = myGoals.filter((g) => g.status === "active" && g.horizon_expired);
  if (expired.length) {
    return {
      severity: "high",
      note: `${expired.length} 个目标已过期 —— 续期 / 换目标 / 归档,三选一`,
    };
  }
  const live = myGoals.filter((g) => g.status === "active");
  if (a.budget > 0 && live.length === 0) {
    return {
      severity: "high",
      note: `占着 ${a.budget}% 配额却没有活目标 —— 要么给它一个目标,要么把配额让出来`,
    };
  }
  if (!objectsBacked) {
    return {
      severity: "info",
      note: `声明了 ${(a.objects ?? []).join(" / ")} 但没有项目在做 —— 只有名字,没有底座`,
    };
  }
  if (a.budget > 0 && projects.length === 0) {
    return { severity: "info", note: "有配额但一个项目都没挂 —— 这个域现在是空转的" };
  }
  return undefined;
}

/**
 * 目标卡投影(ADR 0073 建,0076 瘦身)。
 *
 * ★ 0076 之后它**不再持有 budget/份额/错配** —— 那些是领域层的事。
 * 目标只回答"这一季要拿下什么、到期没有、有没有项目在做"。
 */
export function buildGoals(snap: BrainSnapshot, messages: MessageItem[]): GoalCard[] {
  const recs = snap.goals;
  if (!recs) {
    if (snap.sources?.goals?.ok) throw new Error("Goal 源自报 ok 但缺少顶层 goals");
    return [];
  }

  const projectsOf = (g: string) =>
    (snap.projects ?? []).filter((p) => (p.goals ?? []).includes(g)).map((p) => p.slug);

  return recs.map((g) => {
    const expired = horizonExpired(g.horizon);
    const mine = projectsOf(g.slug);

    // attention 两个来源取最高:① messages 反推(同 ProjectCard)② 本地推导的缺口。
    // ②是刻意加的 —— 即使 messages 通路还没接上,过期目标也必须能浮出来
    // (它是目标层唯一会**主动来找创始人**的字段,ADR 0073 §7 的落地风险对策)。
    const related = messages.filter((m) => m.evidence_ref.href.includes(`/goal/${g.slug}/`));
    const worst = related.reduce<MessageItem | null>(
      (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
      null,
    );
    let local: { severity: Severity; note: string } | undefined;
    if (g.status === "active" && expired) {
      local = { severity: "high", note: `horizon ${g.horizon} 已过 —— 续期 / 改判据 / 归档,三选一` };
    } else if (g.status === "active" && mine.length === 0) {
      local = { severity: "info", note: "没有任何项目在做它 —— 只在嘴上的目标" };
    }
    const attention =
      worst && (!local || RANK[worst.severity] >= RANK[local.severity])
        ? { severity: worst.severity, note: worst.summary }
        : local;

    return {
      slug: g.slug,
      title: g.title,
      why: requiredText(g.why, `goal:${g.slug}.why`),
      area: g.area,
      horizon: g.horizon,
      success: requiredStrings(g.success, `goal:${g.slug}.success`),
      horizon_expired: expired,
      status: g.status,
      projects: mine,
      ...(attention ? { attention } : {}),
    };
  });
}

/**
 * 焦点顶条(ADR 0073 裁决 C):从**独立真相**降为**注意力链的派生投影**。
 *
 * 净收益:消掉一个第二真相源 —— 顶条与领域/目标层不可能不一致,因为它就是它们的一个视图。
 *
 * ★ 0076 后主线取**配额最高的活领域下、horizon 最近的活目标** ——
 * 两个海拔各出一半:领域回答"你说你最在乎哪个",目标回答"那这一季具体是什么"。
 *
 * ⚠️ **默认关**(`OC_FOCUS_DERIVED=1` 才开)。迁移纪律:先并排显示一周,
 * 确认派生结果可读之后再翻默认值 —— 现有 focus 是人工填的,直接切会让顶条突然变样。
 */
export function buildFocus(
  snap: BrainSnapshot,
  areas: AreaCard[],
  goals: GoalCard[],
): CockpitSnapshot["focus"] {
  const manual = {
    mainline: snap.focus?.main_thread ?? "",
    weekly: snap.focus?.week_top ?? [],
    notdoing: snap.focus?.not_doing ?? [],
  };
  if (process.env.OC_FOCUS_DERIVED !== "1") return manual;
  if (areas.length === 0 && goals.length === 0) return manual;

  const liveGoals = goals.filter((g) => g.status === "active");
  const byHorizon = (a: GoalCard, b: GoalCard) =>
    String(a.horizon ?? "9999").localeCompare(String(b.horizon ?? "9999"));

  // 配额最高的活领域(并列取 slug 稳定序,避免顶条每次刷新跳来跳去)
  const topArea = [...areas]
    .filter((a) => a.status === "active")
    .sort((a, b) => b.budget - a.budget || a.slug.localeCompare(b.slug))[0];

  const inTop = topArea ? liveGoals.filter((g) => g.area === topArea.slug) : [];
  const main = [...(inTop.length ? inTop : liveGoals)].sort(byHorizon)[0];

  return {
    mainline: main?.title ?? topArea?.title ?? "",
    weekly: (main?.projects ?? topArea?.projects ?? []).slice(0, 3),
    // 不做 = 被暂停/归档的**领域**(那才是"这段时间我不碰这块")+ 被放弃的目标
    notdoing: [
      ...areas.filter((a) => a.status !== "active").map((a) => a.title),
      ...goals.filter((g) => g.status === "dropped").map((g) => g.title),
    ],
  };
}

// ── 消息甲板 ────────────────────────────────────────────────────────────────

function buildMessages(snap: BrainSnapshot): MessageItem[] {
  // 待人项排在最前:它们是**唯一有明确动作闭集**的一类,其余都是"去看一眼"。
  // 收件箱按可行动性切(`attention.ts::actionabilityOf`),这里给它真实的 `actions`。
  const out: MessageItem[] = [
    ...(snap.pending ?? []).map(fromPending),
    ...(snap.decision_queue ?? []).map(fromDecision),
    ...(snap.health?.components ?? []).filter((c) => c.state === "red").map(fromHealthRed),
    ...deadProbes(snap),
    ...notebookInbox(snap),
  ];
  // 契约 §3:后端已按 severity desc 预排(前端仍会再排一次做防御)
  return out.sort((a, b) => RANK[b.severity] - RANK[a.severity]);
}

/**
 * 待人项 → 可决消息。**这是座舱侧"两个触发点"的那一半。**
 *
 * ⚠️ `actions` 这个字段此前在契约里标着「上下游从来没有填充过」——
 * 现在它被填充了,而且是**唯一**被填充的来源。渲染方按 `endpoint` + `payload` POST 回
 * `/api/board/action`(`board.respond` → brain 的 `work_respond`)。
 *
 * **不要在这里另接 `agent_run_*`**:那会绕开唯一真相(Kanban),
 * 并且手那一面(`/next`)拿不到同样的结果 —— 两个面就分叉了。
 */
function fromPending(p: BrainPendingItem): MessageItem {
  const what = p.tool_call?.title ? `：${p.tool_call.title}` : "";
  const actions: MessageAction[] =
    p.kind === "permission"
      ? p.options.map((o, i) => ({
          label: o.name || o.optionId,
          // 只用来给 UI 挑样式(主/次/危险),不参与语义判定 —— 语义在 optionId。
          kind: o.kind.startsWith("allow") ? "approve" : "reject",
          primary: i === 0,
          endpoint: "/api/board/action",
          payload: {
            action: "board.respond",
            board: p.board,
            task_id: p.card,
            request_id: p.request_id,
            option_id: o.optionId,
          },
        }))
      : [{
          label: "回答",
          kind: "approve",
          primary: true,
          endpoint: "/api/board/action",
          payload: {
            action: "board.respond",
            board: p.board,
            task_id: p.card,
            request_id: p.request_id,
          },
          // `input` 类要人打字 —— UI 据此开输入框,再把 text 补进 payload。
          needsText: true,
        }];
  return {
    id: `hitl-${p.board}-${p.card}-${p.request_id}`,
    // 有人被挡住等你 = 现在就拦着事情往前走。恒为 critical,进 `decide` 档。
    severity: "critical",
    group: "decision",
    summary: `「${p.card_title || p.card}」等你${p.kind === "permission" ? "放行" : "回话"}${what}`,
    evidence_ref: { label: `kanban://${p.board}/${p.card}`, href: `kanban://${p.board}/${p.card}` },
    guide: p.question || undefined,
    actions,
  };
}

function fromDecision(d: DecisionItem): MessageItem {
  const severity: Severity =
    d.kind === "hard_gate" ? "critical" : d.severity === "high" ? "high" : d.severity === "medium" ? "info" : "ok";

  return {
    id: d.id,
    severity,
    group: "decision",
    summary: d.summary,
    evidence_ref: asRef(d.evidence_ref),
    action_ref: d.action_ref ? asRef(d.action_ref) : undefined,
    guide: d.guide,
    // Message 只保留事件指针;Card 的有限动作住按需详情抽屉,不在消息卡复制第二套状态面。
  };
}

function fromHealthRed(c: HealthComponent): MessageItem {
  return {
    id: `infra-${c.name}`,
    severity: c.critical ? "critical" : "high",
    group: "infra",
    summary: `${c.name} 体检为红:${c.detail || "无详情"}`,
    evidence_ref: { label: "infra/core", href: "repo://one-creator/infra/core" },
    guide: "按 Infra core 对象的 recovery.how 恢复;恢复后本条自动消失",
    origin: { kind: "infra", slug: c.name, label: c.area || c.layer || "基础设施" },
  };
}

/** 探头死件(如 ADR 0059 的 gateway_scrape)——不报错,但要让人知道口径缺了一块。 */
function deadProbes(snap: BrainSnapshot): MessageItem[] {
  const probes = (snap.cost as { _probes?: Record<string, boolean> })?._probes ?? {};
  return Object.entries(probes)
    .filter(([, alive]) => !alive)
    .map(([name]) => ({
      id: `cost-probe-${name}`,
      severity: "info" as Severity,
      group: "cost" as const,
      summary: `${name} 成本探头无产出,成本视图缺这一路`,
      evidence_ref: { label: `probe:${name}`, href: `repo://one-creator/team/team-ops/usage` },
      guide: "要么接活探头,要么把它从口径里显式摘掉 —— 别让它长期半死不活",
    }));
}

/**
 * 笔记收件箱积压 —— Notebook 三接点的「③ 觉」(action-plane §8.2)。
 *
 * ## 为什么是**检测残留**,不是定时提醒
 *
 * 定时提醒在 exception-first 的甲板上是非法的:`summary` 那一栏回答的是
 * 「**为什么现在**要看」,而"因为到周五了"不是理由 —— 那种消息会被忽略,
 * 而被忽略的消息会连带把整个甲板的可信度拖下水。
 *
 * 所以触发条件是**系统已经能看出的事实**:你接住了 N 条杂思,但一条都还没整理。
 * 这是"有东西悬着"的客观残留,不是日历。
 *
 * ## 为什么零契约改动
 *
 * `notebook-manager` 本来就是一个独立 project(独立 repo + workspace),
 * 所以 `origin.kind: "project"` 天然成立;`MessageGroup` 里 `digest` 也是现成的。
 * 补 notebook 的正确方式是**让它的异常进消息**,不是给它开一个频道
 * —— 无界内容灌进有界带宽 = 定位反转(§8.3)。
 *
 * ## 为什么恒为 info、且永远不升级
 *
 * 三档信号里(积压 / 判断无痕 / 重复踩坑),积压是**最弱**的那一档:它只说明有东西没整理,
 * 不说明有判断丢了。真正值钱的是"同一类失败第 3 次、笔记里查无结论"那一档 ——
 * 那需要 receipt 交叉比对 + runlog,尚未建成(§9 待确认 #6)。
 * 在那之前,这条不许占 `decision`、不许升 high:抢注意力的弱信号比没有信号更坏。
 */
const NOTEBOOK_INBOX_THRESHOLD = 5;

function notebookInbox(snap: BrainSnapshot): MessageItem[] {
  const entries = snap.learning?.notebook;
  // null = 源不可达。**不可达 ≠ 空** —— 拿"0 条积压"冒充"查过了没有积压"是在编事实。
  if (!Array.isArray(entries)) return [];

  const pending = entries.filter((entry) => {
    const name = typeof entry.name === "string" ? entry.name : "";
    return name.startsWith("inbox/");
  }).length;

  if (pending < NOTEBOOK_INBOX_THRESHOLD) return [];

  return [{
    id: "notebook-inbox-backlog",
    severity: "info",
    group: "digest",
    summary: `笔记收件箱积压 ${pending} 条,还没归档`,
    evidence_ref: { label: "notebook/inbox", href: "notebook://inbox" },
    // 提醒必须**可就地行动**:成本高于它省下的成本,就必然被忽略。
    action_ref: { label: "去行动面", href: "/?v=act" },
    guide: "交给 notebook-manager 归档(fleeting → permanent),或在行动面继续接新的",
    origin: { kind: "project", slug: "notebook-manager", label: "笔记" },
  }];
}

// ── 项目域 ──────────────────────────────────────────────────────────────────

/**
 * 项目域。分组键 = **领域**(ADR 0076),不再是 `category`。
 *
 * 理由:分组键应该是**注意力链上的归属**(这个项目吃的是哪个域的配额),
 * 而 `category` 回答的是"这是什么类型的项目" —— 后者是属性,不是归属。
 * 前端仍可按 category/division/substrate/exposure 切组(那是镜头,不是真相)。
 */
function buildProjects(snap: BrainSnapshot, messages: MessageItem[]): ProjectGroup[] {
  const groups = new Map<string, ProjectCard[]>();
  const areaTitle = new Map((snap.areas ?? []).map((a) => [a.slug, a.title]));

  for (const rec of snap.projects ?? []) {
    const card = toProjectCard(rec, snap, messages);
    // 无 area = 声明层没归属它。**不猜、不归进某个域** ——
    // 它自成一组叫"未归属",那本身就是一张 gap 卡。
    const key = card.area ?? "未归属";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(card);
  }

  return [...groups.entries()].map(([key, projects]) => ({
    key,
    label: areaTitle.get(key) ?? key,
    projects,
  }));
}

/**
 * 这个项目"占着"哪些看板 = 项目板 + 它名下 active WorkItem 的 `wi_*` 板。
 *
 * 与 brain 侧 `workitem_boards.pickup_boards` 是同一个概念,数据也同源
 * (`snap.workitems` 的 `project` + `board`),所以两边不会漂。
 * 终态的活(accepted / canceled)不算 —— 它们的板已经退出所有热路径。
 */
function projectBoards(rec: ProjectRecord, snap: BrainSnapshot, base: string): string[] {
  const out = new Set<string>([base]);
  for (const item of snap.workitems ?? []) {
    if (item.business_status === "accepted" || item.business_status === "canceled") continue;
    if (item.project_ref !== `project://${rec.slug}`) continue;
    const slug = typeof item.board_ref === "string" && item.board_ref.startsWith("kanban://")
      ? item.board_ref.slice("kanban://".length)
      : "";
    if (slug) out.add(slug);
  }
  return [...out];
}

function toProjectCard(
  rec: ProjectRecord,
  snap: BrainSnapshot,
  messages: MessageItem[],
): ProjectCard {
  // 看板按项目切(brief B5):用 `snap.boards`。
  //
  // ★ 2026-08-06:必须**把这个项目的活板一起算进来**。ADR 0087 一活一板之后,
  //   活卡都在 `wi_*` 板上,而这里原本只取 `rec.board ?? rec.slug` 一块 ——
  //   于是项目卡的 running/blocked/ready **常年显示 0**、项目域徽标**永远不亮**,
  //   而项目实际上有一堆活在跑。板集合从 `snap.workitems` 现算(它带 project + board),
  //   与 brain 侧 `workitem_boards` 同源,不另建索引。
  //
  // 三种"拿不到"仍必须与"确实是 0"区分开 —— 全部给 null:
  //   · snap.boards === null      看板不可达(私域查不了)
  //   · 一块板都不在快照里         该项目的板都没出现
  //   · snap.boards === undefined 源没有提供该契约
  const board = rec.board ?? rec.slug;
  const boards = projectBoards(rec, snap, board);
  const states = snap.boards === undefined
    ? undefined
    : boards.map((b) => snap.boards?.[b]).filter((b): b is NonNullable<typeof b> => b != null);

  const counts: Pick<ProjectCard, "running" | "blocked" | "ready"> =
    states != null && states.length > 0
      ? {
          running: states.reduce((n, b) => n + b.running.length, 0),
          blocked: states.reduce((n, b) => n + b.blocked.length, 0),
          ready: states.reduce((n, b) => n + b.ready.length, 0),
        }
      : { running: null, blocked: null, ready: null };

  // attention 同理:消息的 evidence 带的是**卡所在的板**(可能是 wi_*),
  // 只按项目板匹配会让徽标永远不亮。
  const related = messages.filter((m) =>
    boards.some((b) => m.evidence_ref.href.includes(`/${b}/`)));
  const worst = related.reduce<MessageItem | null>(
    (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
    null,
  );

  const memoryRefs = projectMemoryRefs(snap.learning?.memory ?? [], rec.slug);
  const resourceRefs = projectResourceRefs(snap.learning?.resources ?? [], rec.slug);

  return {
    slug: rec.slug,
    title: rec.title || rec.slug,
    category: rec.category || "未分类",
    area: rec.area,
    substrate: rec.substrate ?? "t0",
    // 声明层的路由面 —— 项目卡上最该出现的一段字,原来整条丢在投影里没往下传
    description: rec.description,
    division: rec.division,
    exposure: rec.exposure,
    board: rec.board,
    attention: worst ? { severity: worst.severity, note: worst.summary } : undefined,
    ...counts,
    // 裁决 A:实例归项目。dumper 未接就是 undefined —— 空着,不猜、不填假值
    instances: rec.instances?.map((i) => ({
      kind: (["cron", "workflow", "hand", "card"].includes(i.kind) ? i.kind : "card") as ProjectInstance["kind"],
      name: i.name,
      state: (["running", "blocked", "ready", "dead"].includes(i.state) ? i.state : "ready") as ProjectInstance["state"],
      detail: i.detail,
    })),
    memory_ref: memoryRefs[0],
    memory_refs: memoryRefs.length > 0
      ? memoryRefs
      : undefined,
    resource_refs: resourceRefs.length > 0
      ? resourceRefs
      : undefined,
    goals: rec.goals,
  };
}

function strField(entry: IndexEntry, key: string): string | undefined {
  const value = entry[key];
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function projectMemoryRefs(entries: IndexEntry[], slug: string): Ref[] {
  const refs: Ref[] = [];
  const seen = new Set<string>();
  for (const entry of entries) {
    const entrySlug = strField(entry, "slug") ?? strField(entry, "project");
    const path = strField(entry, "path") ?? strField(entry, "name") ?? "";
    const belongs = entrySlug === slug || path === `projects/${slug}/memory.md` || path.startsWith(`projects/${slug}/`);
    if (!belongs) continue;

    const rel = path.startsWith(`projects/${slug}/`) ? path.slice(`projects/${slug}/`.length) : "memory.md";
    const href = rel === "memory.md" ? `memory://project/${slug}` : `project-memory://${slug}/${rel}`;
    if (seen.has(href)) continue;
    seen.add(href);
    refs.push({ label: `projects/${slug}/${rel}`, href });
  }
  return refs;
}

function projectResourceRefs(entries: IndexEntry[], slug: string): Ref[] {
  const refs: Ref[] = [];
  const seen = new Set<string>();
  for (const entry of entries) {
    const project = strField(entry, "project") ?? strField(entry, "slug");
    const scope = strField(entry, "scope");
    const path = strField(entry, "path") ?? strField(entry, "name");
    if (!path || (project && project !== slug)) continue;
    if (!project && scope === "project") continue;
    if (!project && path.startsWith("projects/") && !path.startsWith(`projects/${slug}/`)) continue;

    const href = strField(entry, "ref")
      ?? (project === slug || path.startsWith(`projects/${slug}/`)
        ? `resource://project/${slug}/${path.replace(/^projects\/[^/]+\//, "")}`
        : `resource://common/${path.replace(/^resources\//, "")}`);
    if (seen.has(href)) continue;
    seen.add(href);
    refs.push({ label: path, href });
  }
  return refs.slice(0, 24);
}

// ── 团队域 ──────────────────────────────────────────────────────────────────

function buildTeam(snap: BrainSnapshot): TeamSummary {
  const roster = snap.team?.roster ?? [];
  const counts = new Map<string, number>();

  for (const r of roster) {
    const division = typeof r.division === "string" ? r.division : null;
    if (division) counts.set(division, (counts.get(division) ?? 0) + 1);
  }

  const portal = buildTeamPortal(snap);
  if (!portal && snap.sources?.team?.ok) {
    throw new Error("Team 源自报 ok 但缺少 team.portal;拒绝降级为角色计数");
  }

  return {
    // portal 在时以它为准(它带 division;roster 索引不一定带)
    roles: portal ? portal.stats.roles : roster.length,
    divisions: portal
      ? divisionCounts(portal.roster)
      : [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([key, count]) => ({ key, label: key, count })),
    portal,
  };
}

function requiredText(value: unknown, field: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(`${field} 是对象定义必填字段`);
  return value;
}

function requiredStrings(value: unknown, field: string): string[] {
  if (!Array.isArray(value) || value.length === 0 || value.some((item) => typeof item !== "string" || !item.trim())) {
    throw new Error(`${field} 至少需要一条非空判据`);
  }
  return value;
}

function divisionCounts(roles: TeamRole[]): TeamSummary["divisions"] {
  const counts = new Map<string, number>();
  for (const r of roles) counts.set(r.division, (counts.get(r.division) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([key, count]) => ({ key, label: key, count }));
}

/**
 * 资源门户投影 —— 私域 `portal.json` 的裁剪版(`docs/design/team-portal-ui.md` §2)。
 *
 * **前端零绑定逻辑**是那份设计的铁律:selector/继承在私域 gen 期就 resolve 完了,
 * 这里只做口径归一(kind 分组、孤儿判定、治理项归一成 severity),不重算任何绑定。
 */
function buildTeamPortal(snap: BrainSnapshot): TeamPortal | undefined {
  const raw = snap.team?.portal;
  if (!raw) return undefined;

  const roster: TeamRole[] = (raw.roles ?? []).map((r) => {
    const groups = Object.entries(r.resources ?? {})
      .map(([kind, names]) => ({ kind, names: names ?? [] }))
      .filter((g) => g.names.length > 0)
      .sort((a, b) => b.names.length - a.names.length);

    return {
      name: r.name,
      division: r.division || "未分组",
      hand: r.hand || "未指定",
      project: r.project && r.project !== "*" ? r.project : undefined,
      is_orchestrator: r.is_orchestrator === true,
      does: r.does ?? "",
      resources: groups,
      resource_count: groups.reduce((n, g) => n + g.names.length, 0),
    };
  });

  const resources: TeamResource[] = (raw.resources ?? []).map((x) => {
    const consumers = x.consumers ?? x.consumers_direct ?? [];
    return {
      name: x.name,
      kind: x.kind || "未分类",
      does: x.does ?? undefined,
      source: x.source ?? undefined,
      division: typeof x.labels?.division === "string" ? x.labels.division : undefined,
      consumers,
      inherited: x.consumers_inherited ?? [],
      orphan: consumers.length === 0,
    };
  });

	  return {
	    stats: {
	      roles: raw.stats?.roles ?? roster.length,
	      resources: raw.stats?.resources ?? resources.length,
      by_kind: Object.entries(raw.stats?.by_kind ?? kindTally(resources))
        .map(([kind, count]) => ({ kind, count }))
        .sort((a, b) => b.count - a.count),
	      marketplaces: raw.stats?.marketplaces ?? 0,
	      pending_drafts: raw.stats?.pending_drafts ?? raw.drafts?.length ?? 0,
	    },
	    roster,
	    resources,
	    drafts: buildTeamDrafts(raw),
	    health: buildTeamHealth(raw),
	  };
	}

function buildTeamDrafts(raw: NonNullable<BrainSnapshot["team"]["portal"]>): TeamResourceDraft[] {
  return (raw.drafts ?? []).map((d) => ({
    draft_id: d.draft_id,
    kind: d.kind || "team_suggestion",
    status: d.status || "pending",
    source: d.source,
    created_at: d.created_at,
    created_by: d.created_by,
    project: d.project,
    role: d.role,
    title: d.title || d.draft_id,
    reason: d.reason || "",
    effect: d.effect,
    name: d.name,
    target_scope: d.target_scope,
    targets: d.targets ?? [],
    legacy: d.legacy,
  }));
}

function kindTally(resources: TeamResource[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const r of resources) out[r.kind] = (out[r.kind] ?? 0) + 1;
  return out;
}

/**
 * 治理信号归一 —— 全部落在 `info`。
 *
 * 刻意不给更高的档:孤儿资源和薄描述是**该收拾的存量**,不是"现在拦着你的事"。
 * 把它们标成 high 会让团队徽标常年亮着,而带宽第一的代价是真 critical 被稀释。
 */
function buildTeamHealth(raw: NonNullable<BrainSnapshot["team"]["portal"]>): TeamHealthItem[] {
  const h = raw.health ?? {};
  return [
    ...(h.orphans ?? []).map((name) => ({
      kind: "orphan" as const,
      name,
      detail: "0 个角色用它 —— 合并、下线,或给它找个消费者",
      severity: "info" as Severity,
    })),
    ...(h.thin_roles ?? []).map((r) => ({
      kind: "thin_role" as const,
      name: r.name,
      detail: `职责描述只有 ${r.len} 字 —— 路由靠它,太薄会被派错活`,
      severity: "info" as Severity,
    })),
    ...(h.no_desc ?? []).map((name) => ({
      kind: "no_desc" as const,
      name,
      detail: "没有描述 —— 大脑无从判断该不该用它",
      severity: "info" as Severity,
    })),
    ...(h.dup_desc ?? []).map((name) => ({
      kind: "dup_desc" as const,
      name,
      detail: "职责描述与其他条目重复 —— 路由边界不清,应合并或重写",
      severity: "info" as Severity,
    })),
  ];
}

// ── 基建域 ──────────────────────────────────────────────────────────────────

function buildInfra(snap: BrainSnapshot): InfraGroup[] {
  const buckets = snap.infra?.buckets ?? {};
  const byLabel = new Map<InfraCategory, InfraCapability[]>();

  for (const [rawCategory, atoms] of Object.entries(buckets)) {
    const category = CATEGORY_LABEL[rawCategory];
    if (!category) continue; // 未知桶不猜,宁可不显示
    if (!byLabel.has(category)) byLabel.set(category, []);
    byLabel.get(category)!.push(...atoms.map(toCapability));
  }

  return CATEGORY_ORDER.filter((c) => byLabel.has(c)).map((category) => ({
    category,
    items: byLabel.get(category)!,
  }));
}

function toCapability(a: InfraAtom): InfraCapability {
  return {
    name: a.name,
    ref: a.ref,
    title: a.title,
    description: a.description,
    domain: a.domain ? (DOMAIN_LABEL[a.domain] ?? a.domain) : undefined,
    layer: a.layer ?? "",
    platform: a.platform,
    engine: a.engine,
    machine_ref: a.machine_ref,
    status: a.status,
    modes: a.modes,
    declared_in: a.declared_in,
    recover_how: a.recover_how,
    presence: a.presence,
    health: a.health,
    critical: a.critical,
    freshness: typeof a.freshness_hours === "number" ? `${a.freshness_hours}h 前` : undefined,
    expectations: a.expectations ?? [],
    impacted_capabilities: a.impacted_capabilities ?? [],
  };
}

// ── 意图两态 ────────────────────────────────────────────────────────────────

function buildIntents(snap: BrainSnapshot, pending: Intent[]): CockpitSnapshot["intents"] {
  const applied = new Set(snap.applied_intents ?? []);

  // 只投影 pending 队列里的意图。ack 的显示窗口正是"私域已应用、公网还没剔除"这一段
  // (PLAN §4.2):在这段里它显示"已应用",被剔除后就该消失 —— 已经落地的事不再占带宽。
  // 刻意**不**为"已 ack 但已出队"的 id 造条目:那样得凭空编一个 target,等于用假数据填契约。
  return pending.map((p) => ({
    id: p.id,
    target: p.target,
    label: intentLabel(p),
    state: (applied.has(p.id) ? "applied" : "submitted") as "applied" | "submitted",
  }));
}

function intentLabel(p: Intent): string {
  // 标签给人看:优先用提案标题,其次「target/slug」,最后退回 id
  if (p.title) return p.title;
  return p.slug ? `${p.target} · ${p.slug}` : p.target;
}

function asRef(raw?: string): Ref {
  return { label: raw ?? "", href: raw ?? "" };
}
