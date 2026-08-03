import type {
  BotRunCreateRequest,
  BotRunDecisionRequest,
  BotRunIntent,
  BotRunObservationRequest,
} from "../../../contract/bot-run.js";
import { ACTION_FLOW_CATALOG } from "../../../contract/action-flow.js";

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

const INTENTS = new Set<BotRunIntent>([
  "ask",
  "change",
  "delegate",
  "manage-infra",
]);
/**
 * 行动闭集 —— 从**构建期**目录派生,不另维护一份(action-plane §7.1:
 * 「行动定义是静态资源、构建期上架,运行时不可增删改」)。
 * 手抄一份 id 列表 = 第二处真相,而漂移的表现是"目录里有这个行动但调不动",最难查。
 */
const ACTION_FLOW_IDS = new Set(ACTION_FLOW_CATALOG.map((flow) => flow.id));
const CALL_ID = /^[A-Za-z0-9._:-]{1,256}$/;

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? (raw as Record<string, unknown>)
    : null;
}

function extraKey(
  source: Record<string, unknown>,
  allowed: readonly string[],
): string | undefined {
  const keys = new Set(allowed);
  return Object.keys(source).find((key) => !keys.has(key));
}

export function acceptBotRunCreate(
  raw: unknown,
  maxQuestionChars: number,
): Accepted<BotRunCreateRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "请求体必须是对象" };
  const extra = extraKey(source, ["question", "context", "intent", "surface", "flow_id"]);
  if (extra) return { ok: false, reason: `BotRun 请求含未知字段:${extra}` };
  if (typeof source.question !== "string")
    return { ok: false, reason: "question 必须是字符串" };
  const question = source.question.trim();
  if (!question) return { ok: false, reason: "缺少 question" };
  if (question.length > maxQuestionChars)
    return { ok: false, reason: `问题最多 ${maxQuestionChars} 字` };
  const intent = source.intent ?? "ask";
  if (typeof intent !== "string" || !INTENTS.has(intent as BotRunIntent)) {
    return { ok: false, reason: "intent 不在闭集" };
  }
  // 缺省 rail = 最窄那一档(action-plane §6):没声明来源的调用方不配拿写工具。
  // fail-safe 方向弄反了就是“忘了传参数 = 默认全权”—— 那是最常见的权限放大路径。
  const surface = source.surface ?? "rail";
  if (surface !== "rail" && surface !== "act") {
    return { ok: false, reason: "surface 不在闭集" };
  }
  // 行动 id 必须在**构建期闭集**里(action-plane §7.1)。认不出就拒绝,**不是忽略** ——
  // "不认识就当没给" = 悄悄退回全量工具集,那正是这道闸要防的权限放大。
  let flowId: string | undefined;
  if (source.flow_id !== undefined) {
    if (typeof source.flow_id !== "string" || !ACTION_FLOW_IDS.has(source.flow_id)) {
      return { ok: false, reason: "flow_id 不在行动闭集" };
    }
    if (surface !== "act") {
      return { ok: false, reason: "flow_id 只在行动面成立(浮窗没有 L1 行动)" };
    }
    flowId = source.flow_id;
  }
  return {
    ok: true,
    value: {
      question,
      intent: intent as BotRunIntent,
      surface,
      ...(flowId === undefined ? {} : { flow_id: flowId }),
      ...(source.context === undefined
        ? {}
        : { context: source.context as BotRunCreateRequest["context"] }),
    },
  };
}

export function acceptBotObservation(
  raw: unknown,
): Accepted<BotRunObservationRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "Observation 必须是对象" };
  const extra = extraKey(source, ["call_id", "state", "observation"]);
  if (extra) return { ok: false, reason: `Observation 含未知字段:${extra}` };
  if (typeof source.call_id !== "string" || !CALL_ID.test(source.call_id)) {
    return { ok: false, reason: "call_id 非法" };
  }
  if (source.state !== "succeeded" && source.state !== "failed") {
    return { ok: false, reason: "state 只允许 succeeded | failed" };
  }
  if (
    typeof source.observation !== "string" ||
    !source.observation.trim() ||
    source.observation.length > 4000
  ) {
    return { ok: false, reason: "observation 长度须为 1-4000" };
  }
  return {
    ok: true,
    value: {
      call_id: source.call_id,
      state: source.state,
      observation: source.observation.trim(),
    },
  };
}

export function acceptBotDecision(
  raw: unknown,
): Accepted<BotRunDecisionRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "Decision 必须是对象" };
  const extra = extraKey(source, ["call_id", "decision"]);
  if (extra) return { ok: false, reason: `Decision 含未知字段:${extra}` };
  if (typeof source.call_id !== "string" || !CALL_ID.test(source.call_id)) {
    return { ok: false, reason: "call_id 非法" };
  }
  if (source.decision !== "approve" && source.decision !== "reject") {
    return { ok: false, reason: "decision 只允许 approve | reject" };
  }
  return {
    ok: true,
    value: { call_id: source.call_id, decision: source.decision },
  };
}
