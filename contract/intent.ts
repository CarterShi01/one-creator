/**
 * 意图契约 —— **权威在私域** `one-creator/dumper/intents.py`,本文件是它的 TS 镜像。
 *
 * ⚠️ 这里的每一条允许集都必须与 `intents.py` 逐字对齐。**不许在公网侧发明字段**:
 * 公网写的是提案,私域 `validate()` 是最后一道**构造式**校验 —— 它只把显式列出的字段
 * 构造进干净副本,公网多带的一律进不去、对不上的一律被拒。
 *
 * 曾经踩过(2026-07-26):公网侧自作主张用了 `op: append` + `path` + `payload`,
 * 而私域只认 `op: upsert` + `slug`/`scope` + `content`。结果是公网自测"全通"、
 * 私域一条也应用不了 —— **两侧各测各的,等于没测**。故本文件末尾附跨语言契约测试。
 *
 * 对应关系(intents.py,经 ADR 0071 扩面):
 *   TARGETS = ("memory", "team", "project")   OPS = ("upsert",)   MAX_CONTENT = 20000
 *   REQUIRED = ("id", "target", "op")
 *   返回字段 = id · target · op · title · scope · slug · category · division · content · submitted_at
 *
 * ★ `exposure` **刻意不在契约里**(ADR 0071 §4):它是数据 scope 的控制器且是单向门
 *   (已出境收不回),只能创始人在私域改。公网建的项目一律落 private。
 *   私域侧的构造式白名单天然挡住它 —— 这里不写只是不给错觉。
 */

export const INTENT_TARGETS = ["memory", "team", "project"] as const;
export const INTENT_OPS = ["upsert"] as const;

export type IntentTarget = (typeof INTENT_TARGETS)[number];
export type IntentOp = (typeof INTENT_OPS)[number];

/** intents.py:MAX_CONTENT */
export const MAX_CONTENT = 20000;

/**
 * intents.py:SLUG_RE —— 首尾字母数字,中间只许 [a-z0-9._-],长度 ≤64。
 *
 * 这不是洁癖:slug 一路流到 `memory_tools.write(scope="project", slug=…)` →
 * `projects_registry.memory_path(slug)` = `os.path.join(root(), slug)`,那里**不做 sanitize**
 * 且 `_project_file(create=True)` 会 `os.makedirs`。slug 传 `../../…` 就能在私域任意可写目录
 * 建 `memory.md` 并写入攻击者可控内容 —— 而那类文件正是要被注入进大脑提示词的东西。
 */
export const SLUG_RE = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

/** 私域 `validate()` 产出的干净副本形状 = bus `cockpit/pending.json` 里每条的形状。 */
export interface Intent {
  id: string;
  target: IntentTarget;
  op: IntentOp;
  title?: string | null;
  /**
   * intents.py:
   * · memory  → 只允许 "project"(公网回流不许写 global memory)
   * · team    → 必须是 "resource" | "role"(ADR 0071 §五二:两个声明源)
   * · project → 不看 scope
   */
  scope: "project" | "resource" | "role";
  slug?: string | null;
  /** project 专用:值域对账 project/core/labels.yaml,不合法即拒。 */
  category?: string | null;
  /** project 专用:值域对账 team/core/labels.yaml(组织树只有一棵)。 */
  division?: string | null;
  /**
   * 语义随 target 变:
   * · memory  → 记忆正文
   * · project → description(唯一路由面,必填)
   * · team    → 该条目的 YAML 映射体(不含 name;name 从 slug 来)
   */
  content: string;
  submitted_at?: string | null;
}
