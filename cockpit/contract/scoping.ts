import type { CockpitSnapshot } from "./cockpit.js";

/**
 * The per-field ownership rules for the snapshot.
 *
 * Why this table exists: the cockpit has over a dozen channels, each backed
 * by one snapshot field. The easiest mistake when adding a user dimension
 * to resources is not writing a wrong rule somewhere but forgetting a field
 * entirely — and a forgotten field shows up as one user seeing another's
 * data in some tab, no error, discovered only when someone takes a
 * screenshot and asks about it.
 *
 * So this does not rely on remembering every tab, it relies on the type
 * system: the table is keyed by every field of the snapshot type, so adding
 * a snapshot field without also giving it a rule here fails to compile.
 * Whoever adds the field is forced to answer "who does this belong to"
 * right then, not three months later when a user discovers it.
 *
 * This table governs partitioning, not visibility — two orthogonal axes,
 * and conflating them causes real problems. Partitioning (this table) asks
 * whether data should be split N ways by user, each with an owner.
 * Visibility (the scoping function and each private-side gate) asks
 * whether a given principal should see it at all. Shared means "not
 * partitioned by user" (it has no owner), not "visible to everyone" — the
 * team roster is unpartitioned, yet a non-founder still cannot see it, an
 * independent, pre-existing authorization decision. Reading "unpartitioned"
 * as "unguarded" would silently loosen a security boundary, and that kind
 * of change looks like a single line in a diff.
 *
 * Four tiers: metadata is not business data at all (timestamps,
 * per-source health), the same for everyone and leaks nothing. Shared
 * covers team and infra, declaration-period data with no owner — written
 * into the repo, reviewed, versioned, and more valuable the more widely
 * shared. Per-user covers runtime resources with exactly one owner always
 * — already filtered by principal on the private side, and any leak here
 * is an incident. Derived is computed from the other two and has no
 * independent existence — its partitioning follows whatever it depends on.
 *
 * The rule in one sentence: declaration-period data is unpartitioned,
 * runtime data belongs to a person. The shared tier is exactly the "team
 * and infra" exception stated elsewhere as the one carve-out from
 * per-user scoping — not a special exemption, but the other side of the
 * same criterion.
 */
export type ScopeRule = "metadata" | "shared" | "per-user" | "derived";

export interface ScopeDecision {
  rule: ScopeRule;
  /** Why this tier applies. A selftest asserts this is non-empty — a rule
  with no reason is not a rule. */
  why: string;
}

/**
 * This table is exhaustive by construction: it is keyed by every field of
 * the snapshot type, so adding a snapshot field without a matching entry
 * here fails to compile.
 */
export const SNAPSHOT_SCOPE: Record<keyof CockpitSnapshot, ScopeDecision> = {
  // ── metadata ──────────────────────────────────────────────────────────────
  generated_at: { rule: "metadata", why: "快照时间戳,不含任何人的业务数据" },
  refreshed_by: {
    rule: "metadata",
    why: "刷新来源标记(dumper / manual)。它说的是这份快照怎么来的,不是谁的数据。",
  },
  sources: {
    rule: "metadata",
    why: "逐源健康(ok/detail)。★ 只出布尔与错误串,**不出数据本身** —— "
      + "否则 detail 里可能带上别人的 board 名。egress 已负责抹路径。",
  },
  storage: {
    rule: "metadata",
    why: "Storage Health 是脱敏运维收据:只含布尔、数字与新鲜度,不含任何人的正文或路径。",
  },

  // shared: team and infra, declaration-period data written into the repo
  // and visible under review
  team: {
    rule: "shared",
    why: "角色 roster 是声明层,单一真相源在 repo,按用户**物化 N 份**而非分叉 —— 故不分区。"
      + "创始人定的『除 team infra 外按用户切』,指的就是这一栏。"
      + "★ 不分区 ≠ 人人可见:partner 依然看不到它(既有授权裁决,smoke 有断言守着)。",
  },
  infra: {
    rule: "shared",
    why: "基建能力注册表(ADR 0068 五桶)同属声明层。它描述的是这套系统有什么能力,"
      + "不是谁在用它 —— 所以没有 owner,不分区。可见性同 team,另有裁决。",
  },
  infraFindings: {
    rule: "shared",
    why: "基建**声明**层的结构性问题(断引用、http 能力落不到组件……)。它谈的是 repo 里"
      + "那几份 YAML 自身对不对,和 infra 同一档:声明期、无 owner、不分区。"
      + "它与 `infra[].health` 刻意分开投 —— 那个是服务有病(去重启),这个是声明有病(去改 YAML)。",
  },

  // per-user: runtime resources, always exactly one owner
  workitems: {
    rule: "per-user",
    why: "一次完整业务改变,owner = created_by_ref。私域 workitem_api 已按 principal 过滤。",
  },
  runs: { rule: "per-user", why: "Run 挂在卡上,卡挂在活上,归属随活走。" },
  runners: {
    rule: "per-user",
    why: "Runner Node 是 principal 的运行期执行容量与续租健康投影,不得跨用户显示。",
  },
  activity: {
    rule: "per-user",
    why: "观测全景是运行期事实:某人的机器上此刻有哪些席位在动、在做什么,"
      + "以及他自己机器上还没接入的目录(**含绝对路径与一句会话首行**)。"
      + "它比 runners 更敏感 —— 那边只有槽位数,这边能画出一个人的工作现场。",
  },
  board_graphs: { rule: "per-user", why: "Card 执行子图;板按活切(ADR 0087),归属随活走。" },
  boards_detail: { rule: "per-user", why: "同上 —— 六列看板是板的投影。" },
  cron: {
    rule: "per-user",
    why: "定时任务会**无人在环地**跑 agent 指令,归属经 tenancy/ownership 旁表。"
      + "★ 此前 partner 侧是 sanitizeCronJobs() 恒空 —— 那是**藏起来**不是隔离:"
      + "job 仍在跑、仍烧额度。W2 改成真过滤。",
  },
  records: { rule: "per-user", why: "回执索引指向具体资源,可见性随被指向的资源。" },
  notebook: {
    rule: "per-user",
    why: "笔记索引(ADR 0090)。notebook 是**创始人的个人知识资产**,典型的运行期资源"
      + "(无界增长、由人持续写),按判据『运行期的归人』落 per-user。"
      + "★ 现状是一个显式配置的 federated Vault，**尚未按用户物理分区** —— "
      + "所以这一档现在靠 panel 侧 `/api/notebook/read` 的 **founder-only 硬拒**兜底,"
      + "而不是靠数据分区。多用户真到来时,这里是必须先改的地方之一,别以为标了 per-user 就已经隔离了。"
      + "★ 索引里只有相对路径,**正文永不进快照**(ADR 0062)。",
  },
  memory: {
    rule: "per-user",
    why: "Memory 索引按当前 principal 的 global/project 可见范围裁剪;正文只按需读取。",
  },
  desk: {
    rule: "per-user",
    why: "Desk 是 authenticated principal 的文件空间;快照只给有界浅层元数据。",
  },
  messages: {
    rule: "per-user",
    why: "异常摘要是从上面那些**派生**的,但它逐条带 evidence_ref —— "
      + "按引用目标的可见性逐条过滤,不能整体放行。",
  },
  focus: {
    rule: "per-user",
    why: "主线/本周/不做 —— 这是**这个人**的注意力框,不是系统状态。",
  },
  intents: { rule: "per-user", why: "待回放意图队列是调用方自己的,不共享。" },

  // derived: visibility follows whatever this depends on
  projects: {
    rule: "derived",
    why: "项目**声明**是共享的(repo 里的 project/core/<slug>.yaml),但**能看见哪些**"
      + "由声明层的 members 决定。共享的是可见性,不是所有权。",
  },
  areas: {
    rule: "derived",
    why: "领域是声明层,但只露出与可见项目相关的那些 —— 否则 member 能从领域列表"
      + "反推出他看不见的项目存在。",
  },
  goals: { rule: "derived", why: "目标同 areas:声明层,可见性跟着可见项目走。" },
};

/** All field names under a given tier, for assertions and projection. */
export function fieldsWithRule(rule: ScopeRule): (keyof CockpitSnapshot)[] {
  return (Object.keys(SNAPSHOT_SCOPE) as (keyof CockpitSnapshot)[])
    .filter((key) => SNAPSHOT_SCOPE[key].rule === rule);
}

/**
 * Unpartitioned fields — no owner, never split N ways by user. This is the
 * explicit list backing the "everything is scoped per user except team and
 * infra" exception, listed here so it can be asserted against.
 *
 * Not a visibility allowlist — see the module docstring on partitioning
 * versus visibility.
 */
export const SHARED_FIELDS = fieldsWithRule("shared");
