import type { AssistantApprovalChoice, AssistantEvent } from "@oc/contract/assistant";

export type ToolStage = "discover" | "open" | "invoke" | "tool";

export interface ToolTrace {
  readonly id: string;
  readonly name: string;
  readonly stage: ToolStage;
  readonly status: "running" | "done" | "failed";
  readonly args?: string | undefined;
  readonly output?: string | undefined;
  readonly argsChars?: number | undefined;
  readonly outputChars?: number | undefined;
  readonly argsTruncated?: boolean | undefined;
  readonly outputTruncated?: boolean | undefined;
}

export interface MessageTimelineItem {
  readonly kind: "message";
  readonly id: string;
  readonly role: "user" | "assistant";
  readonly text: string;
}

export interface ReasoningTimelineItem {
  readonly kind: "reasoning";
  readonly id: string;
  readonly text: string;
}

export interface ToolTimelineItem {
  readonly kind: "tool";
  readonly id: string;
  readonly tool: ToolTrace;
}

export type AssistantTimelineItem = MessageTimelineItem | ReasoningTimelineItem | ToolTimelineItem;

export interface TurnState {
  readonly runId: string | null;
  readonly status: string;
  readonly text: string;
  readonly reasoning: string;
  readonly progress: string;
  readonly usage: number | null;
  readonly cursor: string | null;
  readonly tools: readonly ToolTrace[];
  readonly timeline: readonly AssistantTimelineItem[];
  readonly approval: { readonly id: string; readonly summary: string; readonly choices: readonly AssistantApprovalChoice[] } | null;
  readonly clarification: { readonly id: string; readonly question: string; readonly choices: readonly string[] } | null;
  readonly error: string;
  readonly unknownEvents: number;
}

export function emptyTurn(runId: string | null = null, status = "idle"): TurnState {
  return { runId, status, text: "", reasoning: "", progress: "", usage: null, cursor: null, tools: [], timeline: [], approval: null, clarification: null, error: "", unknownEvents: 0 };
}

export function terminal(status: string): boolean { return ["completed", "failed", "cancelled"].includes(status); }
function record(value: unknown): Record<string, unknown> { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {}; }
function stringValue(row: Record<string, unknown>, ...keys: string[]): string { for (const key of keys) if (typeof row[key] === "string") return row[key]; return ""; }
function display(value: unknown): string | undefined { if (typeof value === "string") return value; try { return value == null ? undefined : JSON.stringify(value, null, 2); } catch { return String(value); } }
function strings(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string").slice(0, 24) : []; }
function numberValue(row: Record<string, unknown>, ...keys: string[]): number | undefined { for (const key of keys) { const item = row[key]; if (typeof item === "number" && Number.isFinite(item) && item >= 0) return item; } return undefined; }
function booleanValue(row: Record<string, unknown>, ...keys: string[]): boolean | undefined { for (const key of keys) if (typeof row[key] === "boolean") return row[key]; return undefined; }
function lastRunning(tools: readonly ToolTrace[]): ToolTrace | undefined { for (let index = tools.length - 1; index >= 0; index -= 1) if (tools[index]?.status === "running") return tools[index]; return undefined; }
function eventKey(event: AssistantEvent, state: TurnState, kind: string): string {
  return String(event.event_id ?? event.id ?? `${kind}-${state.timeline.length}`);
}
function appendTextItem(state: TurnState, event: AssistantEvent, kind: "message" | "reasoning", value: string, delta: boolean): readonly AssistantTimelineItem[] {
  if (!value) return state.timeline;
  const last = state.timeline[state.timeline.length - 1];
  if (kind === "message" && last?.kind === "message" && last.role === "assistant") {
    if (!delta && last.text === value) return state.timeline;
    return [...state.timeline.slice(0, -1), { ...last, text: last.text + value }];
  }
  if (kind === "reasoning" && last?.kind === "reasoning") {
    if (!delta && last.text === value) return state.timeline;
    return [...state.timeline.slice(0, -1), { ...last, text: last.text + (delta ? "" : "\n\n") + value }];
  }
  const id = `${kind}:${eventKey(event, state, kind)}`;
  return [...state.timeline, kind === "message"
    ? { kind, id, role: "assistant", text: value }
    : { kind, id, text: value }];
}
function upsertTimelineTool(timeline: readonly AssistantTimelineItem[], tool: ToolTrace): readonly AssistantTimelineItem[] {
  const id = `tool:${tool.id}`;
  const found = timeline.some((item) => item.kind === "tool" && item.tool.id === tool.id);
  return found
    ? timeline.map((item) => item.kind === "tool" && item.tool.id === tool.id ? { kind: "tool", id, tool } : item)
    : [...timeline, { kind: "tool", id, tool }];
}

export function toolStage(name: string): ToolStage {
  const normalized = name.toLowerCase().replaceAll("-", "_");
  if (normalized.endsWith("contexture_discover")) return "discover";
  if (normalized.endsWith("contexture_open")) return "open";
  if (normalized.endsWith("contexture_invoke_read_only") || normalized.endsWith("contexture_invoke")) return "invoke";
  return "tool";
}

export function applyAssistantEvent(state: TurnState, event: AssistantEvent): TurnState {
  const cursor = typeof event.event_id === "string" ? event.event_id : typeof event.id === "string" ? event.id : state.cursor;
  if (cursor && cursor === state.cursor) return state;
  const payload = Object.keys(record(event.payload)).length ? record(event.payload) : record(event);
  const kind = String(event.type ?? event.event ?? "unknown");
  const next = { ...state, cursor };
  if (["message.delta", "token.delta", "token"].includes(kind)) {
    const value = stringValue(payload, "delta", "text", "content");
    return { ...next, status: "running", text: next.text + value, timeline: appendTextItem(next, event, "message", value, true) };
  }
  if (kind === "reasoning.delta") {
    const value = stringValue(payload, "delta", "text", "content", "message");
    return { ...next, reasoning: next.reasoning + value, timeline: appendTextItem(next, event, "reasoning", value, true) };
  }
  if (["reasoning.available", "reasoning.done"].includes(kind)) {
    const value = stringValue(payload, "delta", "text", "content", "message");
    return { ...next, reasoning: value || next.reasoning, timeline: appendTextItem(next, event, "reasoning", value, false) };
  }
  if (kind === "progress") return { ...next, progress: stringValue(payload, "text", "message", "delta") };
  if (["usage.updated", "usage.final"].includes(kind)) {
    const usage = numberValue(payload, "total_tokens", "tokens", "total");
    return { ...next, usage: usage ?? next.usage };
  }
  if (["run.started", "status"].includes(kind)) return { ...next, status: stringValue(payload, "status") || "running" };
  if (kind === "tool.started") {
    const id = stringValue(payload, "tool_call_id", "toolCallId", "call_id", "id") || `tool-${next.tools.length}`;
    const name = stringValue(payload, "name", "tool", "tool_name") || "tool";
    const args = display(payload.arguments ?? payload.args ?? payload.input);
    const tool: ToolTrace = {
      id, name, stage: toolStage(name), status: "running", args,
      argsChars: numberValue(payload, "arguments_chars", "args_chars") ?? args?.length,
      argsTruncated: booleanValue(payload, "arguments_truncated", "args_truncated"),
    };
    const tools = next.tools.some((item) => item.id === id) ? next.tools.map((item) => item.id === id ? { ...item, ...tool } : item) : [...next.tools, tool];
    const resolved = tools.find((item) => item.id === id) ?? tool;
    return { ...next, tools, timeline: upsertTimelineTool(next.timeline, resolved) };
  }
  if (["tool.updated", "tool.done", "tool.completed", "tool.failed"].includes(kind)) {
    const providedName = stringValue(payload, "name", "tool", "tool_name");
    const id = stringValue(payload, "tool_call_id", "toolCallId", "call_id", "id")
      || (providedName ? next.tools.find((item) => item.status === "running" && item.name === providedName)?.id : lastRunning(next.tools)?.id)
      || `tool-${next.tools.length}`;
    const previous = next.tools.find((item) => item.id === id);
    const name = providedName || previous?.name || "tool";
    const done = kind !== "tool.updated";
    const failed = kind === "tool.failed" || (done && (["failed", "error"].includes(String(payload.status ?? "")) || payload.error === true));
    const args = display(payload.arguments ?? payload.args ?? payload.input);
    const output = display(payload.output ?? payload.result ?? payload.error_message ?? payload.error);
    const tool: ToolTrace = {
      id, name, stage: toolStage(name), status: done ? failed ? "failed" : "done" : "running",
      ...(args === undefined ? {} : { args }), output,
      argsChars: numberValue(payload, "arguments_chars", "args_chars") ?? args?.length ?? previous?.argsChars,
      outputChars: numberValue(payload, "output_chars", "result_chars") ?? output?.length ?? previous?.outputChars,
      argsTruncated: booleanValue(payload, "arguments_truncated", "args_truncated") ?? previous?.argsTruncated,
      outputTruncated: booleanValue(payload, "output_truncated", "result_truncated") ?? previous?.outputTruncated,
    };
    const tools = next.tools.some((item) => item.id === id) ? next.tools.map((item) => item.id === id ? { ...item, ...tool } : item) : [...next.tools, tool];
    const resolved = tools.find((item) => item.id === id) ?? tool;
    return { ...next, tools, timeline: upsertTimelineTool(next.timeline, resolved) };
  }
  if (["approval.requested", "approval.request"].includes(kind)) {
    const offered = strings(payload.choices).filter((choice): choice is AssistantApprovalChoice => ["once", "session", "always", "deny"].includes(choice));
    return { ...next, status: "awaiting_approval", approval: { id: stringValue(payload, "approval_id", "id"), summary: stringValue(payload, "summary", "description", "command") || "该动作需要批准", choices: offered.length ? offered : ["once", "session", "deny"] } };
  }
  if (kind === "approval.resolved") return { ...next, status: "running", approval: null };
  if (kind === "clarify.requested") return { ...next, status: "awaiting_clarification", clarification: { id: stringValue(payload, "clarification_id", "clarify_id", "id"), question: stringValue(payload, "question", "prompt", "text") || "助理需要补充信息", choices: strings(payload.choices_offered ?? payload.choices) } };
  if (kind === "clarify.resolved") return { ...next, status: "running", clarification: null };
  if (["run.completed", "done"].includes(kind)) {
    const fallback = next.text ? "" : stringValue(payload, "output", "text", "content");
    return { ...next, status: "completed", text: next.text || fallback, timeline: appendTextItem(next, event, "message", fallback, true), approval: null, clarification: null };
  }
  if (["run.failed", "error"].includes(kind)) return { ...next, status: "failed", error: stringValue(payload, "safe_message", "message", "error") || "助理运行失败" };
  if (["run.cancelled", "run.canceled"].includes(kind)) return { ...next, status: "cancelled" };
  return { ...next, unknownEvents: next.unknownEvents + 1 };
}
