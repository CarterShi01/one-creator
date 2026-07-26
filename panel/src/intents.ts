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
 * 三个 target 的语义(见 `dumper/apply.py`,经 ADR 0071 扩面):
 * · memory  → 经 `memory_tools.write()`,即手回流学习的同一条既有路径(ADR 0021 / learn_deposit)。
 *   **必须带 slug**,且 slug 要是已存在的项目 —— 那是**顺序要求**(先有项目再写记忆,
 *   同私域先 oc-init 再写 memory),不再是"公网不许建项目"的功能限制(ADR 0071)。
 * · project → 写声明层 `project/core/<slug>.yaml`(ADR 0069),content = description。
 *   exposure **写不了**:它是数据 scope 的单向门,只能创始人在私域改。
 * · team    → **直接改** `team/core/{resources,roster}.yaml`(ADR 0071 推翻了 0064 的"只收推荐")。
 *   scope 区分两个声明源;安全靠私域的 validate_roster —— 红则整文件回滚。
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

  // scope 语义随 target 变(与私域 intents.py 逐字对齐):
  //   memory → 只允许 project · team → 必须 resource|role · project → 不看 scope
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
  // 早失败,别浪费一次跨域往返 —— 三者缺 slug 私域一定拒
  if (target === "memory" && !slug) {
    return { ok: false, reason: "memory 写入需要 slug(项目维度记忆,scope=project)" };
  }
  if (target === "project" && !slug) {
    return { ok: false, reason: "project 意图缺 slug(项目标识 = 看板名 = 记忆 namespace)" };
  }
  if (target === "team" && !slug) {
    return { ok: false, reason: "team 意图缺 slug(= 条目 name)" };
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
      content,
      submitted_at: new Date().toISOString(),
    },
  };
}
