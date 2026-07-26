import { randomUUID } from "node:crypto";
import type { PendingIntent } from "./project.js";

/**
 * 意图受理 —— 公网侧的**第一道**闸(ADR 0063 裁决 D/E)。
 *
 * 摆正定位:**私域那道白名单才是权威**(`dumper/whitelist.py` + `apply.py`)。这里这道是
 * 早失败用的,目的是别把明显非法的东西推上 bus 占位置。**任何"公网校过了就该放行"的想法都是错的**
 * —— 公网写的是提案,不是真相;私域保留最后一道构造式校验。
 *
 * 范围硬钉死在 team + memory 两样(裁决 E)。其余对象仍是只读投影 + 路由指引。
 */

const TARGETS = new Set(["team", "memory"]);
const OPS = new Set(["upsert", "append"]);

/** memory 的写粒度 = `projects/<slug>/memory.md`(线 B 简报 §3.3)。 */
const MEMORY_PATH = /^projects\/[a-z0-9][a-z0-9._-]{0,63}\/memory\.md$/;
/** team 的写落点 = `team/core/*.yaml` 声明。 */
const TEAM_PATH = /^team\/core\/[a-z0-9][a-z0-9._-]{0,63}\.yaml$/;

export interface IntentRequest {
  target?: unknown;
  op?: unknown;
  path?: unknown;
  payload?: unknown;
}

export type IntentCheck = { ok: true; intent: PendingIntent } | { ok: false; reason: string };

export function accept(req: IntentRequest): IntentCheck {
  const target = String(req.target ?? "");
  if (!TARGETS.has(target)) {
    return { ok: false, reason: `target 只允许 team | memory(裁决 E),收到:${target || "空"}` };
  }

  const op = String(req.op ?? "append");
  if (!OPS.has(op)) {
    return { ok: false, reason: `op 只允许 upsert | append,收到:${op}` };
  }

  const path = String(req.path ?? "");
  const pattern = target === "memory" ? MEMORY_PATH : TEAM_PATH;
  if (!pattern.test(path)) {
    return { ok: false, reason: `path 不在 ${target} 的允许集内:${path || "空"}` };
  }

  if (typeof req.payload !== "object" || req.payload === null || Array.isArray(req.payload)) {
    return { ok: false, reason: "payload 必须是对象" };
  }

  return {
    ok: true,
    intent: {
      id: `it-${new Date().toISOString().slice(0, 10).replace(/-/g, "")}-${randomUUID().slice(0, 8)}`,
      target: target as "team" | "memory",
      op,
      path,
      payload: req.payload as Record<string, unknown>,
      submitted_at: new Date().toISOString(),
    },
  };
}
