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
 * Semantics of the three targets:
 *
 * resource appends a page inside an existing Project.
 * project writes the declaration layer, with content mapped to description.
 *         exposure cannot be written: it is a one-way door on data scope,
 *         changed only by the founder on the private side.
 * team    edits the declaration files directly. scope distinguishes two
 *         declaration sources; safety comes from the private side's
 *         validator — a failure rolls back the whole file.
 */

export interface IntentRequest {
  target?: unknown;
  op?: unknown;
  slug?: unknown;
  title?: unknown;
  content?: unknown;
  scope?: unknown;
  parent?: unknown;
  tags?: unknown;
  destination?: unknown;
  /** The next two are controllers, rejected with 400 if received; declared
  only so they can be detected. */
  exposure?: unknown;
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

  // Resource content is always scoped by an existing Project.
  const scope = String(req.scope ?? "project");
  if (target === "resource" && scope !== "project") {
    return { ok: false, reason: `scope 越界:${scope}(Resource 只允许 project)` };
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
  if (!slug) return { ok: false, reason: `${target} 意图缺 slug` };

  // controller fields are rejected explicitly, never silently dropped — a
  // silent drop would make a user believe the change succeeded. Deliberately
  // different from the private side's constructive allowlist (an unpicked
  // field simply does not exist): the public layer must give visible
  // feedback. exposure is a one-way door, what left cannot be recalled;
  // status is lifecycle control and never part of this generic proposal.
  const forbidden = INTENT_READONLY_FIELDS.filter((f) => req[f as keyof IntentRequest] != null);
  if (forbidden.length) {
    return {
      ok: false,
      reason: `字段不可写:${forbidden.join(" / ")} —— 它们是控制器不是数据,只能创始人在私域改`,
    };
  }

  const parent = req.parent == null ? null : String(req.parent);
  if (parent !== null && !SLUG_RE.test(parent)) return { ok: false, reason: "parent 非法" };
  const tags = req.tags == null ? [] : req.tags;
  if (!Array.isArray(tags) || tags.length > 64 || tags.some((tag) =>
    typeof tag !== "string" || !/^[a-z0-9][a-z0-9._-]*(?::[a-z0-9][a-z0-9._-]*)?$/.test(tag))
    || new Set(tags).size !== tags.length) {
    return { ok: false, reason: "tags 必须是最多 64 个不重复的合法标签" };
  }
  const destination = req.destination == null ? null : String(req.destination);
  if (target === "resource" && destination !== null && (
    !destination || destination.startsWith("/") || destination.includes("..")
    || destination.length > 4096
  )) return { ok: false, reason: "destination 必须是 Project 内的安全相对路径" };
  return {
    ok: true,
    intent: {
      id: `it-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${randomUUID().slice(0, 8)}`,
      target: target as IntentTarget,
      op: op as IntentOp,
      title: req.title == null ? null : String(req.title).slice(0, 200),
      scope: scope as Intent["scope"],
      slug,
      parent,
      tags: [...tags].sort(),
      destination,
      content,
      submitted_at: new Date().toISOString(),
    },
  };
}
