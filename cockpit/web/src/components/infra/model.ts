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

export const BUCKET_ORDER = ["机器", "手", "机制", "硬件", "账号"] as const;

/** 桶的一句话定义 —— 放在 tooltip 里,不铺在页面上。 */
export const BUCKET_HINT: Record<string, string> = {
  机器: "能调动的计算节点(machine)",
  硬件: "物理设备,坏了要动手(hardware)",
  手: "具体执行席位(hand):某个 Engine 在某台 Machine 上的实例",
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
 *                            以前把它和 ok 一起塞进折叠,结果整个机器/Hand 两个桶从页面上消失了
 */
export function rowSeverity(row: InfraRow): Severity | null {
  if (row.health === "red") return row.critical ? "critical" : "high";
  if (row.critical && !row.presence) return "high";
  // 承重却一条断言都没有 —— 它不是"现在坏了",是"坏了你也不会知道"。
  if (row.critical && (row.expectations?.length ?? 0) === 0) return "high";
  return null;
}

/**
 * 异常带。**同档之内按波及面排** —— severity 单独答不了"先修哪个"。
 *
 * `cli-proxy-api` 红和 `silverbullet` 红都是 red,但一个会让**每一次模型调用**失败。
 * 用「失能的能力数」而不是「可达节点数」:所有组件都 runs_on 唯一那台 host 机,
 * 节点数没有区分度;能力才是人真正损失的东西。
 */
export function exceptions(rows: InfraRow[]): { row: InfraRow; severity: Severity }[] {
  const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };
  return rows
    .map((row) => ({ row, severity: rowSeverity(row) }))
    .filter((x): x is { row: InfraRow; severity: Severity } => x.severity != null)
    .sort((a, b) =>
      RANK[b.severity] - RANK[a.severity]
      || (b.row.impacted_capabilities?.length ?? 0) - (a.row.impacted_capabilities?.length ?? 0)
      || a.row.name.localeCompare(b.row.name));
}

/**
 * 第四镜头「我的手现在实际能用什么」的行。
 *
 * 本视图的题目是「**我能调动什么**」(ADR-0065 的问句),但前三个镜头都用**组件**
 * 回答,而创始人真正调动的是**能力**。桥就是 `backed_by` 边:
 * 一条 `transport: http` 的能力必然对应一个 infra 对象,它挂了这个能力就静默失能。
 *
 * ⚠️ 这一面 roster / catalog 都答不了 —— 它们只说 bind 了什么,不说**能不能用**。
 */
export interface BackingRow {
  capability: string;
  backing: InfraRow;
}

export function backingRows(rows: InfraRow[]): BackingRow[] {
  return rows
    .flatMap((row) => (row.impacted_capabilities ?? []).map((capability) => ({ capability, backing: row })))
    .sort((a, b) =>
      (HEALTH_RANK[b.backing.health] ?? 0) - (HEALTH_RANK[a.backing.health] ?? 0)
      || a.capability.localeCompare(b.capability));
}

/** 健康排序用"多坏"而不是字母序 —— 人要的是把红的顶上来。表排序与后端镜头共用一份。 */
export const HEALTH_RANK: Record<string, number> = { red: 3, skip: 1, ok: 0 };

/**
 * 第三镜头「哪张牌不在手」的分档(ADR 0076 的 gap 卡形态落到基建频道)。
 *
 * 前两个镜头(按桶 / 按层)回答的都是"**我有什么**";这个镜头回答"**我缺什么**"。
 * 两者不是同一个问题的两种排法 —— 缺口那一面在前两个镜头里只能靠人自己在
 * 几十行里找,而"没人在找的东西 = 不存在"。
 *
 * 四档的判据全部取自原子自己的字段,不推测:
 * · `absent`      声明了要有,实际不在手上(`presence: false`)
 * · `broken`      在手但体检为红(`health: "red"`)
 * · `unverified`  **一条断言都没有**(`expectations.length === 0`)—— 它不是坏,
 *                 是**没有人在看它**。这一档最容易被当成 ok 混过去。
 *
 *                 ⚠️ 判据 2026-08-11 换过:原来是 `critical && health === "skip"`,
 *                 而 `skip` 来自节点上的 `doctor: {check: declared}` —— 那个 null-object
 *                 在断言独立成型后**已经不存在了**("没人看着"现在派生出零条断言)。
 *                 顺带**去掉了 `critical &&` 限制**:一个 `transport:http` 能力的后端
 *                 没人看着,同样是慢性缺口,而它不 critical 就永远不显示。
 * · `unrecoverable` 承重却没声明恢复路径 —— 平时完全看不见,出事那天才发现没人知道怎么修。
 *
 * 一条原子可能同时命中多档(比如既不在手、又没恢复路径),**允许重复出现** ——
 * 每一档是一个待办,不是一次分类;去重会让第二个待办消失。
 */
export const GAP_ORDER = ["absent", "broken", "unverified", "unrecoverable"] as const;
export type GapKind = (typeof GAP_ORDER)[number];

export const GAP_LABEL: Record<GapKind, string> = {
  absent: "声明了但不在手上",
  broken: "在手但坏了",
  unverified: "没有任何断言看着它 —— 不知道它坏没坏",
  unrecoverable: "承重却没声明恢复路径",
};

export const GAP_HINT: Record<GapKind, string> = {
  absent: "presence=false —— 系统以为你有这张牌,实际没有。慢性缺口,不会自己报警",
  broken: "health=red —— doctor 探到了故障",
  unverified: "expectations 为空 —— 这个对象上一条断言都没有。它不是坏,是没人在看它;gateway-default 停 9 天就是这一档的代价",
  unrecoverable: "critical 且无 recover_how —— 平时零成本,出事那天是最贵的一格",
};

export function gapsOf(row: InfraRow): GapKind[] {
  const out: GapKind[] = [];
  if (!row.presence) out.push("absent");
  if (row.health === "red") out.push("broken");
  if ((row.expectations?.length ?? 0) === 0) out.push("unverified");
  if (row.critical && !row.recover_how) out.push("unrecoverable");
  return out;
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
