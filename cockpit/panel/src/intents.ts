import { randomUUID } from "node:crypto";
import {
  INTENT_OPS,
  INTENT_READONLY_FIELDS,
  INTENT_TARGETS,
  MAX_CONTENT,
  SLUG_RE,
  type Intent,
  type IntentOp,
  type IntentTarget,
} from "../../contract/intent.js";

/**
 * Intent acceptance, the first gate on the public side.
 *
 * The private side's own allowlist is the authority; this one only fails
 * fast, to avoid pushing an obviously invalid proposal onto the bus to sit
 * there. "Passed the public check, so it should be accepted" is always wrong
 * — what the public side writes is a proposal, not truth.
 *
 * This file must never carry an allowed set the private side does not have;
 * everything here mirrors the private side's own TS contract. Once the two
 * sides diverge, the public side can pass its own tests while the private
 * side rejects everything — this has happened.
 *
 * Semantics of the five targets:
 *
 * memory  goes through the same existing write path used by hands syncing
 *         learnings back. It requires a slug naming an existing project — an
 *         ordering requirement (a project must exist before memory is
 *         written to it), not a restriction on the public side creating projects.
 * project writes the declaration layer, with content mapped to description.
 *         exposure cannot be written: it is a one-way door on data scope,
 *         changed only by the founder on the private side.
 * team    edits the declaration files directly. scope distinguishes two
 *         declaration sources; safety comes from the private side's
 *         validator — a failure rolls back the whole file.
 * goal    writes the goals declaration, content mapped to why. status cannot
 *         be written; budget is no longer a goal field at all.
 * area    writes the areas declaration, content mapped to why (a permanent
 *         reason). budget/status cannot be written — they are the
 *         denominator the learner is measured against, and a metric must not
 *         be changeable by the party being measured. A newly created area
 *         always lands as an empty shell with budget=0/status=paused.
 */

export interface IntentRequest {
  target?: unknown;
  op?: unknown;
  slug?: unknown;
  title?: unknown;
  content?: unknown;
  scope?: unknown;
  category?: unknown;
  division?: unknown;
  /** Shared by project/goal: the owning area, single-valued. */
  area?: unknown;
  /** goal only. */
  horizon?: unknown;
  /** goal only. */
  success?: unknown;
  /** area only: what counts as healthy — an area has no success criteria,
  only a maintenance standard. */
  standard?: unknown;
  /** area only: this domain's first-class object nouns. */
  objects?: unknown;
  /** project only: which goals it serves, many-to-many. */
  goals?: unknown;
  /** The next three are controllers, rejected with 400 if received; declared
  only so they can be detected. */
  exposure?: unknown;
  budget?: unknown;
  status?: unknown;
}

export type IntentCheck = { ok: true; intent: Intent } | { ok: false; reason: string };

export function accept(req: IntentRequest): IntentCheck {
  const target = String(req.target ?? "");
  if (!(INTENT_TARGETS as readonly string[]).includes(target)) {
    return {
      ok: false,
      reason: `target 只允许 ${INTENT_TARGETS.join(" | ")}(裁决 E),收到:${target || "空"}`,
    };
  }

  // the private side only has upsert today; it fills in as the default, and
  // anything else explicitly given is rejected
  const op = String(req.op ?? "upsert");
  if (!(INTENT_OPS as readonly string[]).includes(op)) {
    return { ok: false, reason: `op 只允许 ${INTENT_OPS.join(" | ")},收到:${op}` };
  }

  const content = typeof req.content === "string" ? req.content : "";
  if (!content.trim()) return { ok: false, reason: "upsert 缺 content" };
  if (content.length > MAX_CONTENT) return { ok: false, reason: `content 超长(>${MAX_CONTENT})` };

  // scope's meaning depends on target, matching the private side exactly:
  //   memory allows only project, team requires resource|role, project ignores scope
  const scope = String(req.scope ?? "project");
  if (target === "memory" && scope !== "project") {
    return { ok: false, reason: `scope 越界:${scope}(公网回流只允许 project)` };
  }
  if (target === "team" && scope !== "resource" && scope !== "role") {
    return { ok: false, reason: `team 意图的 scope 须是 resource | role,收到:${scope}` };
  }

  const slug = req.slug == null ? null : String(req.slug);
  if (slug !== null && !SLUG_RE.test(slug)) {
    return { ok: false, reason: `slug 非法:${slug.slice(0, 80)}(须匹配 ${SLUG_RE.source})` };
  }
  // fail fast rather than wasting a cross-domain round trip; a missing slug on
  // any of these is always rejected on the private side
  if (target === "memory" && !slug) {
    return { ok: false, reason: "memory 写入需要 slug(项目维度记忆,scope=project)" };
  }
  if (target === "project" && !slug) {
    return { ok: false, reason: "project 意图缺 slug(项目标识 = 看板名 = 记忆 namespace)" };
  }
  if (target === "team" && !slug) {
    return { ok: false, reason: "team 意图缺 slug(= 条目 name)" };
  }
  if (target === "goal" && !slug) {
    return { ok: false, reason: "goal 意图缺 slug(目标标识 = project 侧 goals[] 的引用值)" };
  }
  if (target === "area" && !slug) {
    return { ok: false, reason: "area 意图缺 slug(领域标识 = goals/projects 侧 area 的引用值)" };
  }

  // controller fields are rejected explicitly, never silently dropped — a
  // silent drop would make a user believe the change succeeded. Deliberately
  // different from the private side's constructive allowlist (an unpicked
  // field simply does not exist): the public layer must give visible
  // feedback. exposure is a one-way door, what left cannot be recalled;
  // budget/status are the denominator a metric is measured against, and must
  // not be changeable by the party being measured.
  const forbidden = INTENT_READONLY_FIELDS.filter((f) => req[f as keyof IntentRequest] != null);
  if (forbidden.length) {
    return {
      ok: false,
      reason: `字段不可写:${forbidden.join(" / ")} —— 它们是控制器不是数据,只能创始人在私域改`,
    };
  }

  // the owning area; whether it is required on create is judged by the private
  // side, this only checks shape
  const area = req.area == null ? null : String(req.area);
  if (area !== null && !SLUG_RE.test(area)) {
    return { ok: false, reason: `area 非法:${area.slice(0, 40)}(须匹配 ${SLUG_RE.source})` };
  }

  // an area's first-class objects: capitalized English nouns, the same regex
  // as the private side
  let objects: string[] | null = null;
  if (req.objects != null) {
    if (!Array.isArray(req.objects)) return { ok: false, reason: "objects 必须是数组" };
    for (const o of req.objects) {
      if (typeof o !== "string" || !/^[A-Z][A-Za-z]{1,30}$/.test(o)) {
        return {
          ok: false,
          reason: `objects 含非法名:${String(o).slice(0, 40)}(须大写开头的英文名词,如 Opportunity)`,
        };
      }
    }
    objects = req.objects as string[];
  }

  // a project's goals, many-to-many. Whether it is required on create is
  // judged by the private side, which holds the closed set; the public side
  // does shape checking only, since it cannot see the active-goals closed set
  // and would misjudge.
  let goals: string[] | null = null;
  if (req.goals != null) {
    if (!Array.isArray(req.goals)) return { ok: false, reason: "goals 必须是数组" };
    for (const g of req.goals) {
      if (typeof g !== "string" || !SLUG_RE.test(g)) {
        return { ok: false, reason: `goals 含非法 slug:${String(g).slice(0, 40)}` };
      }
    }
    goals = req.goals as string[];
  }
  return {
    ok: true,
    intent: {
      id: `it-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${randomUUID().slice(0, 8)}`,
      target: target as IntentTarget,
      op: op as IntentOp,
      title: req.title == null ? null : String(req.title).slice(0, 200),
      scope: scope as Intent["scope"],
      slug,
      category: req.category == null ? null : String(req.category).slice(0, 40),
      division: req.division == null ? null : String(req.division).slice(0, 40),
      area,
      content,
      ...(target === "goal" && req.horizon != null
        ? { horizon: String(req.horizon).slice(0, 12) }
        : {}),
      ...(target === "goal" && Array.isArray(req.success)
        ? { success: (req.success as unknown[]).map((s) => String(s).slice(0, 200)).slice(0, 10) }
        : {}),
      ...(target === "area" && req.standard != null
        ? { standard: String(req.standard).slice(0, 300) }
        : {}),
      ...(target === "area" && objects ? { objects: objects.slice(0, 12) } : {}),
      ...(goals ? { goals } : {}),
      submitted_at: new Date().toISOString(),
    },
  };
}
