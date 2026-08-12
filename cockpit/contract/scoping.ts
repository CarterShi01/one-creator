import type { CockpitSnapshot } from "./cockpit.js";

/**
 * 快照逐字段的**归属规则**(实施计划 W5)。
 *
 * ## 为什么要有这张表
 *
 * 座舱有十几个频道,每个频道背后是快照上的一个字段。"给资源加用户维度"这件事,
 * 最容易出的错不是某一处写错,而是**漏掉一个字段** —— 而漏掉的表现是
 * 「B 在某个标签页里看到了 A 的东西」,不报错,只在有人截图问起时才被发现。
 *
 * 所以这里不靠"记住所有标签页",靠**类型系统**:
 *
 *   `Record<keyof CockpitSnapshot, ScopeRule>`
 *
 * 往 `CockpitSnapshot` 上加一个字段而不在这里给它定规则 → **编译失败**。
 * 加字段的人被迫当场回答"这东西算谁的",而不是三个月后由用户来发现。
 *
 * ## ⚠️ 这张表管的是**分区**,不是**可见性**
 *
 * 两根**正交**的轴,混了就会出事:
 *
 * - **分区**(本表):这份数据要不要按 user 切成 N 份、每份有个 owner?
 * - **可见性**(`scopeCockpit` 与私域各面的闸):某个 principal 该不该看到它?
 *
 * `shared` 的意思是「**不按用户分区**」(它没有 owner),**不是**「人人可见」。
 * team roster 不分区,但 partner 依然看不到它 —— 那是一条独立的、既有的授权裁决。
 * 把「不分区」读成「不设防」会静默放宽安全边界,而那种改动在 diff 里看起来只是一行。
 *
 * ## 四档规则
 *
 * | 档 | 含义 | 判据 |
 * |---|---|---|
 * | `metadata` | 不是业务数据(时间戳、逐源健康) | 谁看都一样,泄漏不了任何人的东西 |
 * | `shared` | **team infra** —— 声明期的东西,**无 owner** | 人写进 repo、评审、版本化;越共享越值钱 |
 * | `per-user` | 运行期资源,恒有唯一 owner | 私域已按 principal 过滤;串台即事故 |
 * | `derived` | 由上面两者推出,不独立存在 | 分区跟着它依赖的东西走 |
 *
 * 判据一句话:**声明期的不分区,运行期的归人。**
 * `shared` 那一栏恰好就是创始人说的「除了 team infra 之外」的那个 team infra ——
 * 它不是被特殊豁免,它是判据的另一侧。
 */
export type ScopeRule = "metadata" | "shared" | "per-user" | "derived";

export interface ScopeDecision {
  rule: ScopeRule;
  /** 为什么是这一档。会被 selftest 断言非空 —— 没理由的规则等于没规则。 */
  why: string;
}

/**
 * ★ 这张表是**穷举**的。`Record<keyof CockpitSnapshot, …>` 保证了这一点:
 *   `CockpitSnapshot` 加字段而这里不加 → tsc 报 "missing property"。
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

  // ── shared:team infra(声明期,人写进 repo,评审可见)────────────────────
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

  // ── per-user:运行期资源,恒有唯一 owner ───────────────────────────────────
  workitems: {
    rule: "per-user",
    why: "一次完整业务改变,owner = created_by_ref。私域 workitem_api 已按 principal 过滤。",
  },
  runs: { rule: "per-user", why: "Run 挂在卡上,卡挂在活上,归属随活走。" },
  runners: {
    rule: "per-user",
    why: "Runner Node 是 principal 的运行期执行容量与续租健康投影,不得跨用户显示。",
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
      + "★ 现状是单一 vault(物理 ./notebook,独立 repo),**尚未按用户物理分区** —— "
      + "所以这一档现在靠 panel 侧 `/api/notebook/read` 的 **founder-only 硬拒**兜底,"
      + "而不是靠数据分区。多用户真到来时,这里是必须先改的地方之一,别以为标了 per-user 就已经隔离了。"
      + "★ 索引里只有相对路径,**正文永不进快照**(ADR 0062)。",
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

  // ── derived:可见性跟着依赖走 ─────────────────────────────────────────────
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

/** 某一档下的全部字段名(给断言与投影用)。 */
export function fieldsWithRule(rule: ScopeRule): (keyof CockpitSnapshot)[] {
  return (Object.keys(SNAPSHOT_SCOPE) as (keyof CockpitSnapshot)[])
    .filter((key) => SNAPSHOT_SCOPE[key].rule === rule);
}

/**
 * 不分区字段 —— **没有 owner,不按用户切成 N 份**。
 * 这是"除了 team infra 之外都按用户切"里的那个例外,显式列出来便于断言。
 *
 * ⚠️ 再说一次:这**不是**"可见性放行名单"。见文件头 §「这张表管的是分区」。
 */
export const SHARED_FIELDS = fieldsWithRule("shared");
