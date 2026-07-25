/**
 * 四频道投影层(ADR-0065)。
 *
 * 关键不变式:**四频道读同一份 latest.json,不是四个数据源。** 这里只做投影切分,
 * 不新增任何数据结构、不持任何真相。消息尤其是【派生】的——它没有自己的字段,
 * 而是从 decision_queue + 各源失联 + 成本异常聚合出来,每条带 evidence_ref 指回老家。
 */
import type { HealthComponent, Snapshot } from "@/lib/snapshot";
import { deadSources } from "@/lib/snapshot";

export type Channel = "messages" | "projects" | "team" | "infra";

export const CHANNELS: { key: Channel; label: string; q: string }[] = [
  { key: "messages", label: "消息", q: "什么需要我现在看?" },
  { key: "projects", label: "项目", q: "我正在用能力干什么?" },
  { key: "team", label: "团队", q: "我用什么本事?" },
  { key: "infra", label: "基础设施", q: "我能调动什么?" },
];

/** 一条消息 —— 纯派生,永远携带指回老家的引用。 */
export type Message = {
  id: string;
  kind: "decision" | "gate" | "source_down" | "cost_anomaly";
  severity: "high" | "medium" | "low";
  summary: string;
  home: Channel; // 这条消息的老家频道
  evidence_ref: string;
  action_ref?: string;
  guide?: string;
};

/**
 * 消息频道 = 浮在另外三者之上的注意力投影。
 * 三个来源:决策队列(项目)+ 源失联(各频道)+ 成本异常。都不是新数据,是聚合。
 */
export function toMessages(snap: Snapshot): Message[] {
  const out: Message[] = [];

  // 1. 决策队列 → 消息(老家在项目:看板)
  for (const q of snap.decision_queue) {
    out.push({
      id: q.id,
      kind: q.kind === "hard_gate" ? "gate" : "decision",
      severity: (["high", "medium", "low"].includes(q.severity) ? q.severity : "medium") as Message["severity"],
      summary: q.summary,
      home: "projects",
      evidence_ref: q.evidence_ref,
      action_ref: q.action_ref,
      guide: q.guide,
    });
  }

  // 2. 源失联 → 消息。裁决 B:实例型源(kanban/usage)老家在项目;存量型(其余)老家在基础设施
  const instanceSources = new Set(["kanban", "usage"]);
  for (const name of deadSources(snap)) {
    out.push({
      id: `down-${name}`,
      kind: "source_down",
      severity: "medium",
      summary: `${name} 源失联 —— 相关数据不可信`,
      home: instanceSources.has(name) ? "projects" : "infra",
      evidence_ref: `source://${name}: ${snap.sources[name]?.error ?? ""}`,
      guide: "检查该源的探头/服务是否还活着",
    });
  }

  // 3. 成本探头失联 → 消息(老家在基础设施:账号/产能)
  const probes = (snap.cost?._probes ?? {}) as Record<string, boolean>;
  for (const [p, ok] of Object.entries(probes)) {
    if (!ok) {
      out.push({
        id: `cost-probe-${p}`,
        kind: "cost_anomaly",
        severity: "low",
        summary: `成本探头 ${p} 失联 —— 该账号用量看不到`,
        home: "infra",
        evidence_ref: `cost._probes.${p}`,
        guide: "检查该账号/网关的用量探头",
      });
    }
  }

  const rank = { high: 0, medium: 1, low: 2 };
  return out.sort((a, b) => rank[a.severity] - rank[b.severity]);
}

/**
 * 频道内的灵活分组(设计 §4.5):顶层四频道固定,频道内按业务分组、不预先钉死。
 * 消息按类型分组:早报 / 工作流 / 基础设施异常 / 成本异常。前期写死一套,不做可配置。
 */
export const MESSAGE_GROUPS: { key: Message["kind"] | "briefing"; label: string }[] = [
  { key: "briefing", label: "早报" },
  { key: "decision", label: "工作流消息" },
  { key: "gate", label: "工作流消息" },
  { key: "source_down", label: "基础设施异常" },
  { key: "cost_anomaly", label: "成本异常" },
];

export function groupMessages(msgs: Message[]): { label: string; items: Message[] }[] {
  const order = ["早报", "工作流消息", "基础设施异常", "成本异常"];
  const byLabel = new Map<string, Message[]>();
  const labelOf = (k: Message["kind"]) =>
    MESSAGE_GROUPS.find((g) => g.key === k)?.label ?? "其它";
  for (const m of msgs) {
    const l = labelOf(m.kind);
    const bucket = byLabel.get(l) ?? [];
    bucket.push(m);
    byLabel.set(l, bucket);
  }
  return order
    .filter((l) => byLabel.has(l))
    .map((l) => ({ label: l, items: byLabel.get(l)! }));
}

/**
 * 裁决 B:系统健康顺缝劈两半。
 * - 实例死活(runtime / probe 层)→ 项目
 * - 资源存量(host / substrate 层)→ 基础设施
 */
export function splitHealth(comps: HealthComponent[]): {
  instance: HealthComponent[]; // → 项目
  capacity: HealthComponent[]; // → 基础设施
} {
  const capacityLayers = new Set(["host", "substrate"]);
  const instance: HealthComponent[] = [];
  const capacity: HealthComponent[] = [];
  for (const c of comps) {
    if (capacityLayers.has(String(c.layer))) capacity.push(c);
    else instance.push(c);
  }
  return { instance, capacity };
}

/**
 * 项目频道内的业务分组(设计 §4.5)。前期写死一套类别,不做可配置。
 * ⚠ 真实的 per-project 数据源还没有(快照是整板,未按项目切,见 PLAN §7 未决 5),
 * 故这些类别当前是**结构脚手架**——除"当前看板"外都标"待接数据源",诚实不造假。
 */
export const PROJECT_CATEGORIES: { key: string; label: string; note: string }[] = [
  { key: "growth", label: "个人成长", note: "习惯 / 目标 / 复盘 —— 待接数据源" },
  { key: "venture", label: "创业实验", note: "低成本验证的实验项目 —— 待接数据源" },
  { key: "intel", label: "外部信息收集", note: "飞书接入 / 信息抓取 —— 待接数据源" },
  { key: "idea-factory", label: "idea-factory", note: "机会雷达 —— 待接数据源" },
];

/** 项目频道的 read-model。实例维度暂缺数据源(见 PLAN §7 未决 5),先给整板 + 空实例。 */
export function toProjects(snap: Snapshot) {
  const { instance } = splitHealth(snap.health.components);
  return {
    // per-project 切分待 dumper 补;第一版整板作为"当前看板"项目
    board: snap.work_pipeline,
    instanceHealth: instance, // 实例死活(裁决 B)
    categories: PROJECT_CATEGORIES,
    hasPerProject: false, // 明确标注:还没有按项目切
  };
}

/** 基础设施频道:能力/资源存量。裁决 A —— 只列"我有什么牌",不显示实例。 */
export function toInfra(snap: Snapshot) {
  const { capacity } = splitHealth(snap.health.components);
  return {
    capacityHealth: capacity, // 机器/substrate 存量(裁决 B)
    cost: snap.cost, // 账号用量属产能视角
    // 能力清单(配 cron 的能力、管团队的能力…)暂无独立数据源,待 dumper/infra 声明
    capabilities: [] as string[],
  };
}
