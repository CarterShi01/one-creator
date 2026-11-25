import type { Autonomy, Decision, Handling, SeatHealth, WaitingOn } from "@oc/contract/automation";
import type { MessagePriority } from "@oc/contract/message";

export const waitingLabel: Readonly<Record<WaitingOn, string>> = {
  you: "等你", router: "等中控", work: "在做", done: "已结束",
};
export const priorityLabel: Readonly<Record<MessagePriority, string>> = {
  urgent: "紧急", high: "重要", normal: "普通", low: "不急",
};
export const handlingLabel: Readonly<Record<Handling, string>> = {
  record: "只记录", tell: "告诉我", ask: "先问我", auto: "自动建任务",
};
export const autonomyLabel: Readonly<Record<Autonomy, { readonly title: string; readonly detail: string }>> = {
  relay: { title: "只转达", detail: "中控只告诉你发生了什么。你说了，它才建任务。" },
  ask: { title: "先问我", detail: "中控可以提议建任务，你在聊天里同意后才建。" },
  auto: { title: "自动处理", detail: "分类里标了「自动建任务」的类型，中控直接建任务。" },
};
export const healthLabel: Readonly<Record<SeatHealth, string>> = {
  none: "还没有中控", paused: "值守已暂停", waiting: "等它第一次来", on: "正在值守",
  slow: "在值守，但来得慢", absent: "中控没有来",
};

const outcomeLabel: Readonly<Record<Decision["outcome"], string>> = {
  relay: "转达给你", open_work: "建了任务", attach: "并入已有任务", record: "只记录", ignore: "不处理",
};

/** Who did it, in the person's words: the router, another Agent, or themself. */
export function actorLabel(decision: Decision): string {
  if (decision.actor.kind === "person") return "你";
  if (decision.actor.kind === "router") return `中控（${decision.actor.label}）`;
  return decision.actor.label || "Agent";
}

export function decisionSentence(decision: Decision): string {
  const what = outcomeLabel[decision.outcome];
  const pending = decision.confirm === "pending" ? "，等你确认" : "";
  return `${actorLabel(decision)}：${what}${pending}${decision.note ? `。${decision.note}` : ""}`;
}

export function agoLabel(value: string | null | undefined, now = Date.now()): string {
  if (!value) return "从未";
  const seconds = Math.max(0, Math.round((now - Date.parse(value)) / 1000));
  if (Number.isNaN(seconds)) return value;
  if (seconds < 90) return "刚刚";
  if (seconds < 3600) return `${Math.round(seconds / 60)} 分钟前`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)} 小时前`;
  return `${Math.round(seconds / 86400)} 天前`;
}

/** A check-in gap in the words the 中控 page uses: 每 5 分钟 / 每 2 小时. */
export function intervalLabel(seconds: number | null | undefined): string {
  if (seconds == null) return "";
  if (seconds < 90) return "每 1 分钟";
  if (seconds < 5400) return `每 ${Math.round(seconds / 60)} 分钟`;
  return `每 ${Math.round(seconds / 3600)} 小时`;
}

/**
 * Fill the OC's MCP endpoint into a sentence the server wrote with `{endpoint}`.
 * Pass the endpoint from the setup contract (`agentApi.setupInstruction()` →
 * `mcpUrl`): in the desktop client the page's own origin is not the OC. Until
 * that is read, the sentence keeps its placeholder rather than show a wrong address.
 */
export function withEndpoint(sentence: string, endpoint: string | null | undefined): string {
  return endpoint ? sentence.split("{endpoint}").join(endpoint) : sentence;
}
