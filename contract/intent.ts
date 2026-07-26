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
 * 对应关系(intents.py,经 ADR 0071 扩面 · 0073 加 goal · 0076 加 area):
 *   TARGETS = ("memory", "team", "project", "goal", "area")   OPS = ("upsert",)   MAX_CONTENT = 20000
 *   REQUIRED = ("id", "target", "op")
 *   返回字段 = id · target · op · title · scope · slug · category · division · area · content · submitted_at
 *              (target=goal 时额外 horizon · success；target=area 时额外 standard · objects；
 *               target=project 时额外 goals)
 *
 * ★ `exposure` **刻意不在契约里**(ADR 0071 §4):它是数据 scope 的控制器且是单向门
 *   (已出境收不回),只能创始人在私域改。公网建的项目一律落 private。
 *   私域侧的构造式白名单天然挡住它 —— 这里不写只是不给错觉。
 *
 * ★ `budget` / `status` 同理且**更硬**(ADR 0073 裁决 D → 0076 搬到 area 身上):
 *   它们是 project-learner 被考核的分母 —— 指标不能被被测者修改(Goodhart)。
 *   不同的是:这两个字段在公网侧要**显式拒绝**而不是静默忽略 ——
 *   静默忽略会让用户以为改成功了。
 */

export const INTENT_TARGETS = ["memory", "team", "project", "goal", "area"] as const;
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
   * project / goal 共用(ADR 0076):归属领域。**单值**,值域在 apply 侧对账
   * `goal/core/areas.yaml` 的 active 闭集。新建项目/目标必填 —— 无主 = 注意力黑洞。
   */
  area?: string | null;
  /**
   * 语义随 target 变:
   * · memory  → 记忆正文
   * · project → description(唯一路由面,必填)
   * · team    → 该条目的 YAML 映射体(不含 name;name 从 slug 来)
   * · goal    → why(为什么值得占注意力,必填)
   * · area    → why(这个域为什么值得占注意力 —— **永久理由**,不是这一季的)
   */
  content: string;
  /** goal 专用:YYYY-Qn 或 YYYY-MM-DD。 */
  horizon?: string | null;
  /** goal 专用:成功判据。 */
  success?: string[] | null;
  /**
   * area 专用:**什么算健康**。领域永不结束,所以它没有 success,只有维护标准
   * (GTD/PARA 的 maintenance standard)。
   */
  standard?: string | null;
  /** area 专用:该域的一等对象名词。须大写开头的英文名词(`^[A-Z][A-Za-z]{1,30}$`)。 */
  objects?: string[] | null;
  /** project 专用:服务哪些目标(多对多、**可选**)。空 = 维护型项目,只挂领域。 */
  goals?: string[] | null;
  submitted_at?: string | null;
}

/**
 * 任何工具都不可写的字段 —— 公网侧收到它们要**显式 400**,不静默丢弃。
 * 它们都是**控制器,不是数据**:
 *   exposure —— 单向门(已出境收不回)
 *   budget / status —— Goodhart(指标不能被被测者修改)
 */
export const INTENT_READONLY_FIELDS = ["exposure", "budget", "status"] as const;
