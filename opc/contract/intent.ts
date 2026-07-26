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
 * 对应关系(intents.py):
 *   TARGETS = ("memory", "team")   OPS = ("upsert",)   MAX_CONTENT = 20000
 *   REQUIRED = ("id", "target", "op")
 *   返回字段 = id · target · op · title · scope · slug · content · submitted_at
 */

export const INTENT_TARGETS = ["memory", "team"] as const;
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
  /** intents.py:memory 的 scope 越界会被拒,公网回流只允许 project。 */
  scope: "project";
  slug?: string | null;
  content: string;
  submitted_at?: string | null;
}
