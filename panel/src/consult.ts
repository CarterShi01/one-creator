import {
  ASK_MODES,
  CONSULT_PROFILES,
  CONSULT_TASKS,
  MANAGEMENT_PROFILES,
  MANAGEMENT_TASKS,
  PROFILE_PROFILES,
  PROFILE_TASKS,
  VERBATIM_MAX_BYTES,
  parseAskSelection,
  type AskContext,
  type AskMode,
  type ConsultRequest,
  type ConsultScope,
} from "../../contract/consult.js";
import { SLUG_RE } from "../../contract/intent.js";

/**
 * profile 分发请求的**早失败**闸(ADR 0075)—— 照 `intents.ts::accept()` 的风格。
 *
 * ⚠️ **这一层不是安全边界。** 安全边界在私域(`profile_ask.py` 会把同样的校验
 * 原样再跑一遍)。这里存在的理由只有一个:**省一次隧道往返**,顺带给出人读得懂的理由。
 * 两侧都做的原因是 —— **不信任公网**:面板自己就可能被攻陷。
 *
 * 校验顺序即优先级:profile → task → scope → verbatim。
 * 先判 profile 是因为它是**权限**维度,其余是参数维度;权限错要第一时间说清。
 */

export type ConsultCheck =
  | { ok: true; req: ConsultRequest }
  | { ok: false; code: string; reason: string };

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

/** 与私域 `_validate_scope` 同构:**构造式**白名单,只 pick 四个键。 */
function acceptScope(raw: unknown): { ok: true; scope: ConsultScope } | { ok: false; reason: string } {
  if (raw == null) return { ok: true, scope: {} };
  if (typeof raw !== "object" || Array.isArray(raw)) return { ok: false, reason: "scope 必须是对象" };
  const src = raw as Record<string, unknown>;

  // 多余键**显式报错**而不是静默丢弃 —— 与私域的"不 pick 就不存在"不同,是刻意的:
  // 公网这一层要给人看得见的反馈,否则调用方会以为自己传的参数生效了。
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
 * 面板视图键闭集 —— 与 `web/src/nav.ts::NAV_KEYS` 同一套值域。
 * 那边是权威(它决定左栏渲染什么),这里是**受理侧的镜像**;两处同时改。
 */
const ASK_VIEWS = ["home", "runs", "run", "records", "map", "goals", "projects", "team", "infra", "onboarding"] as const;

export function acceptAskMode(raw: unknown): AskMode | null {
  const mode = String(raw ?? "auto");
  return (ASK_MODES as readonly string[]).includes(mode) ? (mode as AskMode) : null;
}

/**
 * 「我现在在看什么」的受理 —— **不合法就整个丢掉,不报错**。
 *
 * 与 `accept()` 的多余键显式报错是**相反**的待遇,理由是两者性质不同:
 * · consult 请求是调用方**主动指定的参数**,判错了要告诉他,否则他以为生效了;
 * · ask context 是 UI **自动附带的线索**,人根本没打这几个字。
 *   为它回一个 400 会让"我就想问句话"变成"面板报错了" —— 那是把便利做成了障碍。
 *
 * 但它**参与控制**(会影响分诊出的 scope),所以必须是闭集 + SLUG_RE,
 * 不能像 `verbatim` 那样放任意文本。这条对偶是刻意的。
 */
export function acceptAskContext(raw: unknown): AskContext | undefined {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return undefined;
  const src = raw as Record<string, unknown>;

  const view = String(src.view ?? "");
  if (!(ASK_VIEWS as readonly string[]).includes(view)) return undefined;

  const sel = src.selection;
  // 选中项非法 → 只丢选中项,保留频道。降级要**逐级降**,不该因为一个坏字段丢掉整条线索。
  const parsed = typeof sel === "string" ? parseAskSelection(sel) : null;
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
      // 把闭集列出来 —— 它是常量,泄漏它没有风险,而不列出来会让人反复试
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
    // ★ 按**字节**量,不是 .length —— 中文一个字 3 字节,按字符量会让 2000 字中文过闸,
    //   到私域再被截断,用户只看到答案莫名其妙短了一截。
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

/** 冒烟:闭集 / 构造式 scope / 路径穿越 / 字节长度。 */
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

  // ── acceptAskContext:当前视野的受理(常驻对话栏)────────────────────────────
  // 它**参与控制**(影响分诊 scope),所以必须闭集 + SLUG_RE —— 与 verbatim 相反待遇。
  const ctxGood = acceptAskContext({ view: "goals", selection: "venture" });
  chk("合法视野带选中项被收下", ctxGood?.view === "goals" && ctxGood?.selection === "venture", ctxGood);
  const typed = acceptAskContext({ view: "team", selection: "role:team-consult" });
  chk("typed 对象视野按闭集收下", typed?.selection === "role:team-consult", typed);
  const mismatched = acceptAskContext({ view: "projects", selection: "role:team-consult" });
  chk("typed 对象类型与频道不一致时只丢选中项", mismatched?.view === "projects" && !mismatched.selection, mismatched);

  const ctxBadView = acceptAskContext({ view: "settings" });
  chk("闭集外的 view **整个丢掉**(返 undefined,不报错)", ctxBadView === undefined, ctxBadView);

  const ctxInjSel = acceptAskContext({ view: "team", selection: "a;rm -rf /" });
  chk("选中项注入形状被剥掉、但保留频道(逐级降级)",
    ctxInjSel?.view === "team" && ctxInjSel?.selection === undefined, ctxInjSel);

  const ctxTrav = acceptAskContext({ view: "infra", selection: "../../etc/passwd" });
  chk("选中项路径穿越被剥掉、保留频道", ctxTrav?.view === "infra" && ctxTrav?.selection === undefined, ctxTrav);

  const ctxNull = acceptAskContext(undefined);
  chk("无上下文 → undefined(不是空对象)", ctxNull === undefined, ctxNull);

  const pass = out.every(Boolean);
  console.log(`\nconsult selftest: ${out.filter(Boolean).length} 过 · ${out.filter((x) => !x).length} 败`);
  return pass;
}
