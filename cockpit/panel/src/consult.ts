import {
  CONSULT_PROFILES,
  CONSULT_TASKS,
  MANAGEMENT_PROFILES,
  MANAGEMENT_TASKS,
  PROFILE_PROFILES,
  PROFILE_TASKS,
  VERBATIM_MAX_BYTES,
  parseBotSelection,
  type BotContext,
  type ConsultRequest,
  type ConsultScope,
} from "../../contract/consult.js";
import { SLUG_RE } from "../../contract/intent.js";
import { NAV_KEYS } from "../../contract/surface.js";

/**
 * A fail-fast gate on profile dispatch requests, in the same style as the
 * intent acceptance gate.
 *
 * This layer is not a security boundary — the real boundary is on the
 * private side, which runs the same validation again independently. This
 * exists for exactly one reason: to save a tunnel round trip, with a
 * human-readable reason attached along the way. Both sides validate for
 * the same reason everywhere else in this codebase: the public side is not trusted.
 *
 * Validation order is priority order: profile, task, scope, verbatim.
 * Profile comes first because it is a permission dimension while the rest
 * are parameter dimensions — a permission error should be surfaced immediately.
 */

export type ConsultCheck =
  | { ok: true; req: ConsultRequest }
  | { ok: false; code: string; reason: string };

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

/** Isomorphic to the private-side scope validator: a constructive
 allowlist picking exactly four keys. */
function acceptScope(raw: unknown): { ok: true; scope: ConsultScope } | { ok: false; reason: string } {
  if (raw == null) return { ok: true, scope: {} };
  if (typeof raw !== "object" || Array.isArray(raw)) return { ok: false, reason: "scope 必须是对象" };
  const src = raw as Record<string, unknown>;

  // an extra key is explicitly rejected rather than silently dropped —
  // deliberately different from the private side's constructive allowlist,
  // where an unpicked field simply does not exist: this public layer must
  // give visible feedback, or a caller would assume the extra parameter took effect
  const extra = Object.keys(src).filter((k) => !["goal", "project", "infra", "since"].includes(k));
  if (extra.length) return { ok: false, reason: `scope 只允许 goal|project|infra|since,多了:${extra.join(",")}` };

  const scope: ConsultScope = {};
  for (const k of ["goal", "project", "infra"] as const) {
    const v = src[k];
    if (v == null) continue;
    if (typeof v !== "string" || !SLUG_RE.test(v)) {
      return { ok: false, reason: `scope.${k} 非法 slug:${String(v).slice(0, 60)}` };
    }
    scope[k] = v;
  }
  const since = src.since;
  if (since != null) {
    if (typeof since !== "string" || !DATE_RE.test(since)) {
      return { ok: false, reason: "scope.since 应为 YYYY-MM-DD" };
    }
    if (since > new Date().toISOString().slice(0, 10)) {
      return { ok: false, reason: "scope.since 不得晚于今天" };
    }
    scope.since = since;
  }
  return { ok: true, scope };
}

/**
 * The panel's view-key closed set, sharing the same domain as the
 * frontend's own nav keys — that side is the authority, deciding what the
 * left column renders; this is the acceptance-side mirror, and both must
 * change together.
 */
/**
 * Accepts "what am I currently looking at" — an invalid value is dropped
 * entirely, never rejected with an error.
 *
 * The opposite treatment from the extra-key rejection above, deliberately,
 * because the two are different in kind: a consult request's fields are
 * parameters a caller actively specified, and a mistake there must be
 * surfaced or the caller assumes it took effect; this context is a clue the
 * UI attaches automatically, which a person never typed at all — returning
 * an error for it would turn "I just want to ask a question" into "the
 * panel is broken," turning a convenience into an obstacle.
 *
 * But it does participate in control, affecting the scope auto-triage
 * derives, so it must still be a closed set plus a slug pattern, never
 * free text like verbatim. This duality is deliberate.
 */
export function acceptBotContext(raw: unknown): BotContext | undefined {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return undefined;
  const src = raw as Record<string, unknown>;

  const view = String(src.view ?? "");
  if (!(NAV_KEYS as readonly string[]).includes(view)) return undefined;

  const sel = src.selection;
  // an invalid selection drops only the selection, keeping the channel —
  // degradation should happen one level at a time, never discarding the
  // whole clue over one bad field
  const parsed = typeof sel === "string" ? parseBotSelection(sel) : null;
  const allowedKinds: Partial<Record<string, readonly string[]>> = {
    goals: ["area", "goal"],
    projects: ["project"],
    team: ["role", "team-resource"],
    infra: ["infra"],
  };
  const selection = parsed && (!parsed.kind || allowedKinds[view]?.includes(parsed.kind)) ? sel as string : undefined;

  return selection ? { view, selection } : { view };
}

export function accept(raw: unknown): ConsultCheck {
  if (raw == null || typeof raw !== "object") {
    return { ok: false, code: "bad_request", reason: "请求体必须是对象" };
  }
  const req = raw as Record<string, unknown>;

  const profile = String(req.profile ?? "");
  if (!(PROFILE_PROFILES as readonly string[]).includes(profile)) {
    return {
      ok: false,
      code: "profile_not_allowed",
      // the closed set is listed out in full — it's a constant, no risk in
      // exposing it, and omitting it would leave someone guessing
      reason: `profile 只允许 ${PROFILE_PROFILES.join(" | ")},收到:${profile || "空"}`,
    };
  }

  const task = String(req.task ?? "");
  if (!(PROFILE_TASKS as readonly string[]).includes(task)) {
    return {
      ok: false,
      code: "task_not_allowed",
      reason: `task 只允许 ${PROFILE_TASKS.join(" | ")},收到:${task || "空"}`,
    };
  }
  const readOnlyPair = (CONSULT_PROFILES as readonly string[]).includes(profile)
    && (CONSULT_TASKS as readonly string[]).includes(task);
  const managementPair = (MANAGEMENT_PROFILES as readonly string[]).includes(profile)
    && (MANAGEMENT_TASKS as readonly string[]).includes(task);
  if (!readOnlyPair && !managementPair) {
    return { ok: false, code: "task_not_allowed", reason: `${profile} 不允许 task=${task}` };
  }

  const sc = acceptScope(req.scope);
  if (!sc.ok) return { ok: false, code: "bad_scope", reason: sc.reason };

  let verbatim: string | undefined;
  if (req.verbatim != null) {
    if (typeof req.verbatim !== "string") {
      return { ok: false, code: "bad_request", reason: "verbatim 必须是字符串" };
    }
    // measured in bytes, not character length — a CJK character is 3
    // bytes, so counting characters would let 2000 CJK characters through
    // this gate only to be truncated on the private side, leaving a user
    // staring at an answer that's mysteriously cut short
    const bytes = Buffer.byteLength(req.verbatim, "utf8");
    if (bytes > VERBATIM_MAX_BYTES) {
      return {
        ok: false,
        code: "verbatim_too_long",
        reason: `verbatim ${bytes} 字节,上限 ${VERBATIM_MAX_BYTES}(按字节;中文一字 3 字节)`,
      };
    }
    verbatim = req.verbatim;
  }

  return {
    ok: true,
    req: {
      profile: profile as ConsultRequest["profile"],
      task: task as ConsultRequest["task"],
      ...(Object.keys(sc.scope).length ? { scope: sc.scope } : {}),
      ...(verbatim ? { verbatim } : {}),
    },
  };
}

/** Smoke coverage: the closed set, the constructive scope, path
 traversal, and byte length. */
export function selftest(): boolean {
  const out: boolean[] = [];
  const chk = (d: string, c: boolean, got?: unknown) => {
    console.log((c ? "  ✓ " : "  ✗ ") + d + (c ? "" : `  | got: ${JSON.stringify(got)}`));
    out.push(c);
  };

  const good = accept({ profile: "project-learner", task: "review", scope: { goal: "venture" } });
  chk("合法请求通过", good.ok && good.req.scope?.goal === "venture", good);

  const manage = accept({ profile: "infra-manager", task: "manage", scope: { infra: "core-host" } });
  chk("显式基建管理组合通过", manage.ok && manage.req.scope?.infra === "core-host", manage);

  const crossed = accept({ profile: "infra-manager", task: "review" });
  chk("管理 profile 不能伪装咨询", !crossed.ok && crossed.code === "task_not_allowed", crossed);

  const badP = accept({ profile: "cto", task: "review" });
  chk("非白名单 profile 被拒", !badP.ok && badP.code === "profile_not_allowed", badP);

  const oldWhitelist = accept({ profile: "team-builder", task: "review" });
  chk("team-builder 不在白名单(它有写工具,ADR 0075 §3.1 点名有误)",
    !oldWhitelist.ok && oldWhitelist.code === "profile_not_allowed", oldWhitelist);

  const badT = accept({ profile: "team-consult", task: "apply" });
  chk("非法 task 被拒", !badT.ok && badT.code === "task_not_allowed", badT);

  const trav = accept({ profile: "project-learner", task: "review", scope: { project: "../../etc/passwd" } });
  chk("scope slug 路径穿越被拒", !trav.ok && trav.code === "bad_scope", trav);

  const inj = accept({ profile: "project-learner", task: "review", scope: { goal: "a;rm -rf /" } });
  chk("scope slug 注入形状被拒", !inj.ok && inj.code === "bad_scope", inj);

  const extra = accept({ profile: "project-learner", task: "review", scope: { evil: "x" } });
  chk("scope 多余键**显式报错**(不静默丢弃)", !extra.ok && extra.code === "bad_scope", extra);

  const future = accept({ profile: "project-learner", task: "review", scope: { since: "2099-01-01" } });
  chk("scope.since 晚于今天被拒", !future.ok && future.code === "bad_scope", future);

  const longCn = accept({ profile: "project-learner", task: "review", verbatim: "中".repeat(700) });
  chk("verbatim 按**字节**量(700 中文 = 2100 字节 > 2000)",
    !longCn.ok && longCn.code === "verbatim_too_long", longCn);

  const okCn = accept({ profile: "project-learner", task: "review", verbatim: "中".repeat(600) });
  chk("600 中文(1800 字节)放行", okCn.ok, okCn);

  // acceptBotContext: accepting the current view — it participates in
  // control (affects the auto-triage scope), so it must be a closed set
  // plus a slug pattern, the opposite treatment from verbatim
  const ctxGood = acceptBotContext({ view: "goals", selection: "venture" });
  chk("合法视野带选中项被收下", ctxGood?.view === "goals" && ctxGood?.selection === "venture", ctxGood);
  const typed = acceptBotContext({ view: "team", selection: "role:team-consult" });
  chk("typed 对象视野按闭集收下", typed?.selection === "role:team-consult", typed);
  const mismatched = acceptBotContext({ view: "projects", selection: "role:team-consult" });
  chk("typed 对象类型与频道不一致时只丢选中项", mismatched?.view === "projects" && !mismatched.selection, mismatched);

  const ctxBadView = acceptBotContext({ view: "settings" });
  chk("闭集外的 view **整个丢掉**(返 undefined,不报错)", ctxBadView === undefined, ctxBadView);

  const ctxInjSel = acceptBotContext({ view: "team", selection: "a;rm -rf /" });
  chk("选中项注入形状被剥掉、但保留频道(逐级降级)",
    ctxInjSel?.view === "team" && ctxInjSel?.selection === undefined, ctxInjSel);

  const ctxTrav = acceptBotContext({ view: "infra", selection: "../../etc/passwd" });
  chk("选中项路径穿越被剥掉、保留频道", ctxTrav?.view === "infra" && ctxTrav?.selection === undefined, ctxTrav);

  const ctxNull = acceptBotContext(undefined);
  chk("无上下文 → undefined(不是空对象)", ctxNull === undefined, ctxNull);

  const pass = out.every(Boolean);
  console.log(`\nconsult selftest: ${out.filter(Boolean).length} 过 · ${out.filter((x) => !x).length} 败`);
  return pass;
}
