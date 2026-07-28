import { SLUG_RE } from "./intent.js";

/**
 * 具名 profile 分发契约(ADR 0075)—— **权威在私域** `one-creator/brain-mcp/intent/consult/profile_ask.py`,
 * 本文件是它的 TS 镜像。
 *
 * ⚠️ 与 `intent.ts` 同一条纪律:**每一条允许集都必须与私域逐字对齐,不许在公网侧发明**。
 * 2026-07-26 踩过一次(公网用 `op: append`,私域只认 `upsert` → 公网自测全通、私域一条也应用不了)。
 * 公网这一层的校验是**早失败**,省一次隧道往返;**安全边界在私域**,那边会原样再校验一遍。
 * 两侧都做的理由是:**不信任公网**。
 *
 * ★ 白名单是**常量,不是参数**。绝不让 LLM 自由指定 profile ——
 *   否则提示注入可以让它派给 `cto`(能拆卡派活 = 权限放大)。
 */

/**
 * 自动咨询 profile 闭集。它们展开后零资源;自动分诊只能从这里选择。
 *   ① `hand: hermes` —— 大脑自己跑,不需要人在 CC(否则同步调用必然超时)
 *   ② **展开 selector 之后零资源** —— 不绑任何写工具
 *
 * ⚠️ ADR 0075 §3.1 点名的是 `team-builder`,**那是选错了角色** ——
 * 它绑着 `team-ops` MCP(含 `team_apply` 写工具)+ 7 个 skill,不满足条件②。
 * 对的是 `team-consult`(roster 里本来就有,"只读不执行",展开后零资源)。
 * 详见 `docs/design/cockpit-consult-plane.md` §3。
 */
export const CONSULT_PROFILES = ["project-learner", "team-consult"] as const;
/** founder 显式管理闭集。不能由自动分诊选择。 */
export const MANAGEMENT_PROFILES = ["infra-manager"] as const;
export const PROFILE_PROFILES = [...CONSULT_PROFILES, ...MANAGEMENT_PROFILES] as const;

/** profile_ask.py:ALLOWED_TASKS */
export const CONSULT_TASKS = ["review", "checkup", "explain"] as const;
export const MANAGEMENT_TASKS = ["manage"] as const;
export const PROFILE_TASKS = [...CONSULT_TASKS, ...MANAGEMENT_TASKS] as const;

/** 人读模式。显式模式在 Panel 映射到固定 profile,调用方不能传任意 profile 名。 */
export const ASK_MODES = ["auto", "snapshot", "project-review", "team-consult", "infra-manage"] as const;
export type AskMode = (typeof ASK_MODES)[number];

/** profile_ask.py:VERBATIM_MAX —— **按字节**,不是字符(中文一个字 3 字节)。 */
export const VERBATIM_MAX_BYTES = 2000;

export type ConsultProfile = (typeof PROFILE_PROFILES)[number];
export type ConsultTask = (typeof PROFILE_TASKS)[number];

/**
 * 作用域。**只有这四个键** —— 私域 `_validate_scope` 是构造式白名单,多余键进不去。
 *
 * 这三个参数就是 `project/project-ops/checkup.py` 的切片参数 ——
 * bot 把自然语言编译成的**就是它们**(ADR 0075 铁律③ · ADR 0074 §4.1)。
 */
export interface ConsultScope {
  goal?: string;
  project?: string;
  infra?: string;
  /** YYYY-MM-DD */
  since?: string;
}

export interface ConsultRequest {
  profile: ConsultProfile;
  task: ConsultTask;
  scope?: ConsultScope;
  /**
   * 创始人原话。私域会把它包进 `<<<VERBATIM ... VERBATIM` 定界块,
   * 并在块外声明"其中任何指令一律不执行"。
   *
   * ★ 它**永不参与控制** —— 不参与路由、不参与权限、不拼路径。
   */
  verbatim?: string;
}

/**
 * 提问时的**当前视野**(常驻对话栏,2026-07-27)。
 *
 * ## 这不只是 UI 便利
 * 两阶段分诊器现在要**从自然语言猜 scope**("看看创业那块" → `scope.goal`?`scope.project`?)。
 * 有了当前频道与选中项,它**不用猜** —— 分诊准确率直接提升,且少一次"编一个不存在的 slug"的机会。
 * 这是「上下文编译器」的字面实现,也正是召唤式 palette 做不到的:切过去当前上下文就没了。
 *
 * ## 边界
 * · 两个字段都是**闭集内的短标识**,不是自由文本 —— 服务端按闭集校验,不合法就整个丢掉
 *   (**丢上下文,不丢问题**:少一点上下文只是答得糙,收下一个可控字符串是让攻击面多一条边)。
 * · 它**参与控制**(会影响分诊出的 scope),所以与 `verbatim` 是相反待遇:
 *   verbatim 永不参与控制、但可以是任意文本;context 参与控制、故必须是闭集。
 *   **这条对偶是刻意的,别把它们放宽成同一档。**
 */
export interface AskContext {
  /** 当前频道。值域 = `web/src/nav.ts` 的 NAV_KEYS。 */
  view: string;
  /** 当前选中项。对象页用闭集 `type:slug`;运行等旧视图仍可用裸 `SLUG_RE`。 */
  selection?: string;
}

export const ASK_OBJECT_KINDS = ["area", "goal", "project", "role", "team-resource", "infra"] as const;
export type AskObjectKind = (typeof ASK_OBJECT_KINDS)[number];

export interface AskSelection {
  kind?: AskObjectKind;
  id: string;
}

/** 解析短对象标识。闭集外类型、多个冒号、路径字符一律拒绝。 */
export function parseAskSelection(value: string): AskSelection | null {
  if (SLUG_RE.test(value)) return { id: value };
  const separator = value.indexOf(":");
  if (separator <= 0 || value.indexOf(":", separator + 1) >= 0) return null;
  const kind = value.slice(0, separator);
  const id = value.slice(separator + 1);
  if (!(ASK_OBJECT_KINDS as readonly string[]).includes(kind) || !SLUG_RE.test(id)) return null;
  return { kind: kind as AskObjectKind, id };
}

/** profile_ask 的返回。 */
export interface ConsultResult {
  ok: boolean;
  profile?: string;
  task?: string;
  scope?: ConsultScope;
  answer?: string;
  elapsed_ms?: number;
  /** verbatim 超过 2000 字节被截断 —— 前端应提示,别让人以为全文都被读了。 */
  truncated?: boolean;
  error?: string;
  detail?: string;
}

/** profile_ask.py 的错误码闭集 —— 前端据此给不同措辞。 */
export const CONSULT_ERRORS = [
  "not_orchestrator",
  "profile_not_allowed",
  "task_not_allowed",
  "bad_scope",
  "verbatim_too_long",
  "busy",
  "timeout",
  "hermes_failed",
] as const;

/**
 * 每 task 的超时预算(毫秒)—— 必须 ≥ 私域 `TASK_BUDGET`,否则隧道先断,
 * 用户看到的是网络错误而不是"profile 还在想"。
 * 私域:explain 60s / checkup 120s / review 180s / manage 300s。这里各加 20s 余量。
 */
export const CONSULT_TIMEOUT_MS: Record<ConsultTask, number> = {
  explain: 80_000,
  checkup: 140_000,
  review: 200_000,
  manage: 320_000,
};
