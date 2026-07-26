import type { InfraCapability, InfraGroup, Severity } from "../../types";

/**
 * 基建域的两个**正交维度**(ADR-0068 的核心裁决:两个组织维度永不合并进一棵树)。
 *
 *   桶(category) = **产能视角** —— "我能调动什么牌":机器 / 硬件 / 手 / 机制 / 账号
 *   层(layer)    = **拓扑视角** —— "它长在系统的哪一层":L0 宿主 → L4 数据
 *
 * 同一条能力原子同时挂在两个维度上(hermes-agent 既是 mechanism 桶,又在 compose 层)。
 * 所以正确的界面不是"选一个维度建树",而是**同一张表换两种分组**。
 */

export const BUCKET_ORDER = ["机器", "硬件", "手", "机制", "账号"] as const;

/** 桶的一句话定义 —— 放在 tooltip 里,不铺在页面上。 */
export const BUCKET_HINT: Record<string, string> = {
  机器: "能调动的计算节点(machine)",
  硬件: "物理设备,坏了要动手(hardware)",
  手: "执行引擎 —— CC / Codex 这类(agent);角色与经验在 team/core/hands.yaml",
  机制: "脑自己的机制(mechanism),按功能域再分",
  账号: "凭证 / 额度 / 配额(account)",
};

/**
 * 五层拓扑,**从下往上**(ADR-0058 / system-topology.md)。
 * 顺序固定:它是物理依赖顺序,底层塌了上面全塌 —— 排序本身就是信息。
 */
export const LAYER_ORDER = ["host", "compose", "in-container", "remote-node", "data-store"] as const;

export const LAYER_LABEL: Record<string, string> = {
  host: "L0 宿主",
  compose: "L1 容器栈",
  "in-container": "L2 容器内",
  "remote-node": "L3 跨机节点",
  "data-store": "L4 数据",
};

export const LAYER_HINT: Record<string, string> = {
  host: "宿主上的东西:docker daemon / tailscale / crontab / nginx",
  compose: "docker-compose 起的服务",
  "in-container": "容器内部的调度:gateway / 原生 cron / dispatcher",
  "remote-node": "跨机节点与外部的手",
  "data-store": "状态与凭证落在哪儿",
};

export interface InfraRow extends InfraCapability {
  bucket: string;
}

export function flatten(groups: InfraGroup[]): InfraRow[] {
  return groups.flatMap((g) => g.items.map((item) => ({ ...item, bucket: g.category })));
}

/**
 * 一条原子当前"要不要你管"。
 *
 * · red                    → 坏了。承重的算 critical,否则 high
 * · 承重但不在手上          → 声明了要有、实际没有。这同样是异常,只是慢性的
 * · 其余(含 skip)         → 不占带宽。**skip 不是坏**,是 doctor 够不着(跨机/外部手),
 *                            以前把它和 ok 一起塞进折叠,结果整个机器/手两个桶从页面上消失了
 */
export function rowSeverity(row: InfraRow): Severity | null {
  if (row.health === "red") return row.critical ? "critical" : "high";
  if (row.critical && !row.presence) return "high";
  return null;
}

export function exceptions(rows: InfraRow[]): { row: InfraRow; severity: Severity }[] {
  const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };
  return rows
    .map((row) => ({ row, severity: rowSeverity(row) }))
    .filter((x): x is { row: InfraRow; severity: Severity } => x.severity != null)
    .sort((a, b) => RANK[b.severity] - RANK[a.severity]);
}

export const HEALTH_TONE: Record<InfraCapability["health"], { label: string; color: string }> = {
  ok: { label: "正常", color: "var(--ok)" },
  red: { label: "故障", color: "var(--crit)" },
  // "skip" 直译成 skip 是把实现细节丢给人读。它的意思是:doctor 探不到,不代表坏
  skip: { label: "未检", color: "var(--muted)" },
};

export function tallyBy(rows: InfraRow[], pick: (r: InfraRow) => string | undefined) {
  const m = new Map<string, number>();
  for (const r of rows) {
    const k = pick(r);
    if (k) m.set(k, (m.get(k) ?? 0) + 1);
  }
  return m;
}

export function matchRow(row: InfraRow, q: string): boolean {
  if (!q) return true;
  const s = q.toLowerCase();
  return (
    row.name.toLowerCase().includes(s) ||
    row.bucket.includes(s) ||
    (row.domain ?? "").includes(s) ||
    (LAYER_LABEL[row.layer] ?? row.layer).toLowerCase().includes(s) ||
    (row.declared_in ?? "").toLowerCase().includes(s)
  );
}
