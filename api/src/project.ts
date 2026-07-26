import type {
  CockpitSnapshot,
  InfraCapability,
  InfraCategory,
  InfraGroup,
  MessageItem,
  ProjectCard,
  ProjectGroup,
  Ref,
  Severity,
  TeamSummary,
} from "../../contract/cockpit.js";
import type {
  BrainSnapshot,
  DecisionItem,
  HealthComponent,
  InfraAtom,
  ProjectRecord,
} from "../../contract/snapshot.js";
import type { Intent } from "../../contract/intent.js";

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
  hardware: "硬件",
  agent: "手",
  mechanism: "机制",
  account: "账号",
};

const CATEGORY_ORDER: InfraCategory[] = ["机器", "硬件", "手", "机制", "账号"];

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

  return redact({
    generated_at: snap.generated_at,
    refreshed_by: snap.generator?.includes("dumper") ? "dumper" : "manual",
    sources: Object.fromEntries(
      Object.entries(snap.sources ?? {}).map(([k, v]) => [
        k,
        v.error ? { ok: v.ok, detail: v.error } : { ok: v.ok },
      ]),
    ),
    focus: {
      mainline: snap.focus?.main_thread ?? "",
      weekly: snap.focus?.week_top ?? [],
      notdoing: snap.focus?.not_doing ?? [],
    },
    messages,
    projects: buildProjects(snap, messages),
    team: buildTeam(snap),
    infra: buildInfra(snap),
    intents: buildIntents(snap, pending),
  });
}

// ── 消息甲板 ────────────────────────────────────────────────────────────────

function buildMessages(snap: BrainSnapshot): MessageItem[] {
  const out: MessageItem[] = [
    ...(snap.decision_queue ?? []).map(fromDecision),
    ...(snap.health?.components ?? []).filter((c) => c.state === "red").map(fromHealthRed),
    ...deadProbes(snap),
  ];
  // 契约 §3:后端已按 severity desc 预排(前端仍会再排一次做防御)
  return out.sort((a, b) => RANK[b.severity] - RANK[a.severity]);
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
    // actions 刻意为空:公网面只写 team/memory 意图(ADR 0063 裁决 E),
    // 看板放行/解阻不在双向范围内 —— 给 action_ref 指路,不给假按钮。
  };
}

function fromHealthRed(c: HealthComponent): MessageItem {
  return {
    id: `infra-${c.name}`,
    severity: c.critical ? "critical" : "high",
    group: "infra",
    summary: `${c.name} 体检为红:${c.detail || "无详情"}`,
    evidence_ref: { label: "infra/system.yaml", href: `repo://one-creator/infra/system.yaml#${c.name}` },
    guide: "按 system.yaml 该条目的 recovery.how 恢复;恢复后本条自动消失",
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

// ── 项目域 ──────────────────────────────────────────────────────────────────

function buildProjects(snap: BrainSnapshot, messages: MessageItem[]): ProjectGroup[] {
  const pipeline = snap.work_pipeline;
  const groups = new Map<string, ProjectCard[]>();

  for (const rec of snap.projects ?? []) {
    const card = toProjectCard(rec, snap, pipeline, messages);
    const key = card.category;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(card);
  }

  return [...groups.entries()].map(([key, projects]) => ({ key, label: key, projects }));
}

function toProjectCard(
  rec: ProjectRecord,
  snap: BrainSnapshot,
  pipeline: BrainSnapshot["work_pipeline"],
  messages: MessageItem[],
): ProjectCard {
  // 看板目前是整板快照、未按项目切(PLAN §7 未决 5):只有 board 对得上才认这份计数,
  // 对不上就是 0 —— 不把别的项目的实例算到这个项目头上。
  const mine = pipeline?.board && rec.board === pipeline.board;

  const related = messages.filter((m) => m.evidence_ref.href.includes(`/${rec.board ?? rec.slug}/`));
  const worst = related.reduce<MessageItem | null>(
    (acc, m) => (acc == null || RANK[m.severity] > RANK[acc.severity] ? m : acc),
    null,
  );

  const hasMemory = (snap.learning?.memory ?? []).some((e) => e.slug === rec.slug);

  return {
    slug: rec.slug,
    title: rec.title || rec.slug,
    category: rec.category || "未分类",
    substrate: rec.substrate ?? "t0",
    attention: worst ? { severity: worst.severity, note: worst.summary } : undefined,
    running: mine ? (pipeline.running?.length ?? 0) : 0,
    blocked: mine ? (pipeline.blocked?.length ?? 0) : 0,
    ready: mine ? (pipeline.ready?.length ?? 0) : 0,
    memory_ref: hasMemory
      ? { label: `projects/${rec.slug}/memory.md`, href: `memory://${rec.slug}` }
      : undefined,
  };
}

// ── 团队域 ──────────────────────────────────────────────────────────────────

function buildTeam(snap: BrainSnapshot): TeamSummary {
  const roster = snap.team?.roster ?? [];
  const counts = new Map<string, number>();

  for (const r of roster) {
    const division = typeof r.division === "string" ? r.division : null;
    if (division) counts.set(division, (counts.get(division) ?? 0) + 1);
  }

  return {
    roles: roster.length,
    divisions: [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([key, count]) => ({ key, label: key, count })),
  };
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
    domain: a.domain ? (DOMAIN_LABEL[a.domain] ?? a.domain) : undefined,
    layer: a.layer ?? "",
    declared_in: a.declared_in,
    recover_how: a.recover_how,
    presence: a.presence,
    health: a.health,
    critical: a.critical,
    freshness: typeof a.freshness_hours === "number" ? `${a.freshness_hours}h 前` : undefined,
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
