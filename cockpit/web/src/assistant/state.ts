import type {
  AssistantApprovalChoice,
  AssistantEvent,
  AssistantRunStatus,
} from "../../../contract/assistant.js";

export interface AssistantToolCard {
  id: string;
  name: string;
  stage: "discover" | "open" | "invoke" | "tool";
  status: "running" | "done" | "failed";
  args?: string;
  output?: string;
  argsChars?: number;
  outputChars?: number;
  argsTruncated?: boolean;
  outputTruncated?: boolean;
}

export interface AssistantApproval {
  id: string;
  summary: string;
  choices: AssistantApprovalChoice[];
}

export interface AssistantClarification {
  id: string;
  question: string;
  choices: string[];
}

export interface AssistantTurnState {
  runId: string | null;
  sessionId: string | null;
  status: AssistantRunStatus | string;
  text: string;
  reasoning: string;
  progress: string | null;
  title: string | null;
  usage: number | null;
  tools: AssistantToolCard[];
  approval: AssistantApproval | null;
  clarification: AssistantClarification | null;
  error: string | null;
  unknownEvents: number;
  lastEventId: string | null;
}

export function emptyAssistantTurn(
  runId: string | null = null, sessionId: string | null = null,
): AssistantTurnState {
  return {
    runId, sessionId, status: "queued", text: "", reasoning: "", progress: null,
    title: null, usage: null, tools: [], approval: null, clarification: null,
    error: null, unknownEvents: 0, lastEventId: null,
  };
}

function payloadOf(event: AssistantEvent): Record<string, unknown> {
  return event.payload && typeof event.payload === "object" ? event.payload : event;
}

function typeOf(event: AssistantEvent): string {
  return String(event.type ?? event.event ?? "message.raw");
}

function textOf(value: Record<string, unknown>): string {
  for (const key of ["delta", "text", "content", "message", "output"]) {
    if (typeof value[key] === "string") return value[key];
  }
  return "";
}

function idOf(value: Record<string, unknown>, ...keys: string[]): string {
  for (const key of keys) if (typeof value[key] === "string") return value[key];
  return "";
}

function display(value: unknown): string | undefined {
  if (typeof value === "string") return value;
  if (value == null) return undefined;
  try { return JSON.stringify(value, null, 2); } catch { return String(value); }
}

function numberOf(value: Record<string, unknown>, ...keys: string[]): number | undefined {
  for (const key of keys) {
    const item = value[key];
    if (typeof item === "number" && Number.isFinite(item) && item >= 0) return item;
  }
  return undefined;
}

function boolOf(value: Record<string, unknown>, ...keys: string[]): boolean | undefined {
  for (const key of keys) if (typeof value[key] === "boolean") return value[key];
  return undefined;
}

export function assistantToolStage(name: string): AssistantToolCard["stage"] {
  const normalized = name.toLowerCase().replaceAll("-", "_");
  if (normalized.endsWith("contexture_discover")) return "discover";
  if (normalized.endsWith("contexture_open")) return "open";
  if (normalized.endsWith("contexture_invoke_read_only")
    || normalized.endsWith("contexture_invoke")) return "invoke";
  return "tool";
}

function list(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string").slice(0, 24);
}

export function reduceAssistantEvent(
  state: AssistantTurnState, event: AssistantEvent,
): AssistantTurnState {
  const eventId = typeof event.event_id === "string"
    ? event.event_id : typeof event.id === "string" ? event.id : null;
  if (eventId && eventId === state.lastEventId) return state;
  const payload = payloadOf(event);
  const type = typeOf(event);
  const next = {
    ...state,
    lastEventId: eventId ?? state.lastEventId,
  };
  if (type === "message.delta" || type === "token.delta" || type === "token") {
    return { ...next, text: next.text + textOf(payload), status: "running" };
  }
  if (type === "reasoning.delta") return { ...next, reasoning: next.reasoning + textOf(payload) };
  if (type === "reasoning.available" || type === "reasoning.done") {
    return { ...next, reasoning: textOf(payload) || next.reasoning };
  }
  if (type === "progress") return { ...next, progress: textOf(payload) || null };
  if (type === "title.updated") return { ...next, title: idOf(payload, "title", "text") || null };
  if (type === "usage.updated" || type === "usage.final") {
    const raw = payload.total_tokens ?? payload.tokens ?? payload.total;
    return { ...next, usage: typeof raw === "number" && Number.isFinite(raw) ? raw : next.usage };
  }
  if (type === "run.started" || type === "status") {
    return { ...next, status: typeof payload.status === "string" ? payload.status : "running" };
  }
  if (type === "tool.started") {
    const id = idOf(payload, "tool_call_id", "toolCallId", "call_id", "id") || `tool-${next.tools.length}`;
    const name = idOf(payload, "name", "tool", "tool_name") || "tool";
    const args = display(payload.arguments ?? payload.args ?? payload.input);
    const card: AssistantToolCard = {
      id, name, stage: assistantToolStage(name), status: "running", args,
      argsChars: numberOf(payload, "arguments_chars", "args_chars") ?? args?.length,
      argsTruncated: boolOf(payload, "arguments_truncated", "args_truncated"),
    };
    return {
      ...next,
      tools: next.tools.some((tool) => tool.id === id)
        ? next.tools.map((tool) => tool.id === id ? { ...tool, ...card } : tool)
        : [...next.tools, card],
    };
  }
  if (["tool.updated", "tool.done", "tool.completed", "tool.failed"].includes(type)) {
    const name = idOf(payload, "name", "tool", "tool_name") || "tool";
    const id = idOf(payload, "tool_call_id", "toolCallId", "call_id", "id")
      || next.tools.find((tool) => tool.status === "running" && tool.name === name)?.id
      || `tool-${next.tools.length}`;
    const previous = next.tools.find((tool) => tool.id === id);
    const done = type !== "tool.updated";
    const failed = type === "tool.failed" || (done && (["error", "failed"].includes(String(payload.status ?? ""))
      || payload.error === true));
    const args = display(payload.arguments ?? payload.args ?? payload.input);
    const output = display(payload.output ?? payload.result ?? payload.error_message ?? payload.error);
    const patch: AssistantToolCard = {
      id, name, stage: assistantToolStage(name), status: done ? (failed ? "failed" : "done") : "running",
      ...(args === undefined ? {} : { args }), output,
      argsChars: numberOf(payload, "arguments_chars", "args_chars") ?? args?.length ?? previous?.argsChars,
      outputChars: numberOf(payload, "output_chars", "result_chars") ?? output?.length ?? previous?.outputChars,
      argsTruncated: boolOf(payload, "arguments_truncated", "args_truncated") ?? previous?.argsTruncated,
      outputTruncated: boolOf(payload, "output_truncated", "result_truncated") ?? previous?.outputTruncated,
    };
    return {
      ...next,
      tools: next.tools.some((tool) => tool.id === id)
        ? next.tools.map((tool) => tool.id === id ? { ...tool, ...patch } : tool)
        : [...next.tools, patch],
    };
  }
  if (type === "approval.requested" || type === "approval.request") {
    const offered = list(payload.choices).filter(
      (choice): choice is AssistantApprovalChoice => ["once", "session", "always", "deny"].includes(choice),
    );
    return {
      ...next, status: "awaiting_approval",
      approval: {
        id: idOf(payload, "approval_id", "id"),
        summary: idOf(payload, "summary", "description", "command") || "该动作需要批准",
        choices: offered.length ? offered : ["once", "session", "deny"],
      },
    };
  }
  if (type === "approval.resolved") return { ...next, status: "running", approval: null };
  if (type === "clarify.requested") {
    return {
      ...next, status: "awaiting_clarification",
      clarification: {
        id: idOf(payload, "clarification_id", "clarify_id", "id"),
        question: idOf(payload, "question", "prompt", "text") || "助理需要你补充信息",
        choices: list(payload.choices_offered ?? payload.choices),
      },
    };
  }
  if (type === "clarify.resolved") return { ...next, status: "running", clarification: null };
  if (type === "run.completed" || type === "done") {
    return { ...next, status: "completed", text: next.text || textOf(payload), approval: null, clarification: null };
  }
  if (type === "run.failed" || type === "error") {
    return { ...next, status: "failed", error: idOf(payload, "safe_message", "message", "error") || "助理运行失败" };
  }
  if (type === "run.cancelled" || type === "run.canceled") return { ...next, status: "cancelled" };
  return { ...next, unknownEvents: next.unknownEvents + 1 };
}

export function isAssistantTerminal(status: string): boolean {
  return ["completed", "failed", "cancelled"].includes(status);
}
