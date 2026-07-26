import { randomUUID } from "node:crypto";
import {
  INTENT_OPS,
  INTENT_TARGETS,
  MAX_CONTENT,
  SLUG_RE,
  type Intent,
  type IntentOp,
  type IntentTarget,
} from "../../contract/intent.js";

/**
 * 意图受理 —— 公网侧的**第一道**闸(ADR 0063 裁决 D/E)。
 *
 * 摆正定位:**私域 `dumper/intents.py` 那道白名单才是权威**,这里这道只是早失败,
 * 目的是别把明显非法的东西推上 bus 占位置。任何"公网校过了就该放行"的想法都是错的
 * —— 公网写的是提案,不是真相。
 *
 * 因此本文件**不许有私域没有的允许集**:允许集全部来自 `contract/intent.ts`(私域的 TS 镜像)。
 * 两侧规则一旦分叉,就会出现"公网自测全通、私域一条也应用不了"的假象 —— 已实测踩过。
 *
 * 两个 target 的语义(见 `dumper/apply.py`):
 * · memory → 经 `memory_tools.write()`,即手回流学习的同一条既有路径(ADR 0021 / learn_deposit)。
 *   **必须带 slug**,且 slug 还要是注册表里已存在的项目(私域第二道:公网不许凭空建项目)。
 * · team  → 落 `.oc-suggestions.json` **推荐台账**,不是改 yaml。
 *   `team_tools` / `materialize/api` 根本没有程序化写 `team/core/*.yaml` 的入口;
 *   ADR-0064 定的就是"公网只收推荐,由大脑/创始人裁决"。**别假装存在一条不存在的写入路径。**
 */

export interface IntentRequest {
  target?: unknown;
  op?: unknown;
  slug?: unknown;
  title?: unknown;
  content?: unknown;
  scope?: unknown;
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

  // 私域 OPS 目前只有 upsert;缺省填它,显式传别的一律拒(允许集不是拒绝集)
  const op = String(req.op ?? "upsert");
  if (!(INTENT_OPS as readonly string[]).includes(op)) {
    return { ok: false, reason: `op 只允许 ${INTENT_OPS.join(" | ")},收到:${op}` };
  }

  const content = typeof req.content === "string" ? req.content : "";
  if (!content.trim()) return { ok: false, reason: "upsert 缺 content" };
  if (content.length > MAX_CONTENT) return { ok: false, reason: `content 超长(>${MAX_CONTENT})` };

  // scope:私域对 memory 只允许 project,越界直接拒。这里同口径。
  const scope = String(req.scope ?? "project");
  if (scope !== "project") {
    return { ok: false, reason: `scope 越界:${scope}(公网回流只允许 project)` };
  }

  const slug = req.slug == null ? null : String(req.slug);
  if (slug !== null && !SLUG_RE.test(slug)) {
    return { ok: false, reason: `slug 非法:${slug.slice(0, 80)}(须匹配 ${SLUG_RE.source})` };
  }
  // memory 是逐项目记忆,没有 slug 私域一定拒 —— 早失败,别浪费一次跨域往返
  if (target === "memory" && !slug) {
    return { ok: false, reason: "memory 写入需要 slug(项目维度记忆,scope=project)" };
  }

  return {
    ok: true,
    intent: {
      id: `it-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${randomUUID().slice(0, 8)}`,
      target: target as IntentTarget,
      op: op as IntentOp,
      title: req.title == null ? null : String(req.title).slice(0, 200),
      scope: "project",
      slug,
      content,
      submitted_at: new Date().toISOString(),
    },
  };
}
