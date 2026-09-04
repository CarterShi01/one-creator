import type { AssistantApprovalChoice, AssistantEvent } from "@oc/contract/assistant";

export interface ToolTrace { readonly id: string; readonly name: string; readonly status: "running" | "done" | "failed"; readonly detail?: string; }
export interface TurnState {
  readonly runId: string | null; readonly status: string; readonly text: string; readonly progress: string;
  readonly cursor: string | null; readonly tools: readonly ToolTrace[];
  readonly approval: { readonly id: string; readonly summary: string; readonly choices: readonly AssistantApprovalChoice[] } | null;
  readonly clarification: { readonly id: string; readonly question: string; readonly choices: readonly string[] } | null;
  readonly error: string;
}
export function emptyTurn(runId: string | null = null, status = "idle"): TurnState { return { runId, status, text: "", progress: "", cursor: null, tools: [], approval: null, clarification: null, error: "" }; }
export function terminal(status: string): boolean { return ["completed", "failed", "cancelled"].includes(status); }
function record(value: unknown): Record<string, unknown> { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {}; }
function stringValue(row: Record<string, unknown>, ...keys: string[]): string { for (const key of keys) if (typeof row[key] === "string") return row[key]; return ""; }
function display(value: unknown): string { if (typeof value === "string") return value; try { return value == null ? "" : JSON.stringify(value, null, 2); } catch { return String(value); } }
function strings(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []; }

export function applyAssistantEvent(state: TurnState, event: AssistantEvent): TurnState {
  const cursor = typeof event.event_id === "string" ? event.event_id : typeof event.id === "string" ? event.id : state.cursor;
  if (cursor && cursor === state.cursor) return state;
  const payload = Object.keys(record(event.payload)).length ? record(event.payload) : record(event);
  const kind = String(event.type ?? event.event ?? "unknown");
  const next = { ...state, cursor };
  if (["message.delta", "token.delta", "token"].includes(kind)) return { ...next, status: "running", text: next.text + stringValue(payload, "delta", "text", "content") };
  if (kind === "progress") return { ...next, progress: stringValue(payload, "text", "message", "delta") };
  if (["run.started", "status"].includes(kind)) return { ...next, status: stringValue(payload, "status") || "running" };
  if (kind === "tool.started") {
    const id = stringValue(payload, "tool_call_id", "id") || `tool-${next.tools.length}`;
    const tool: ToolTrace = { id, name: stringValue(payload, "name", "tool") || "tool", status: "running", detail: display(payload.arguments ?? payload.args ?? payload.input) };
    return { ...next, tools: next.tools.some((item) => item.id === id) ? next.tools.map((item) => item.id === id ? tool : item) : [...next.tools, tool] };
  }
  if (["tool.updated", "tool.done", "tool.completed"].includes(kind)) {
    const id = stringValue(payload, "tool_call_id", "id") || `tool-${next.tools.length}`;
    const failed = ["failed", "error"].includes(String(payload.status ?? ""));
    const tool: ToolTrace = { id, name: stringValue(payload, "name", "tool") || "tool", status: kind === "tool.updated" ? "running" : failed ? "failed" : "done", detail: display(payload.output ?? payload.result ?? payload.error_message) };
    return { ...next, tools: next.tools.some((item) => item.id === id) ? next.tools.map((item) => item.id === id ? tool : item) : [...next.tools, tool] };
  }
  if (["approval.requested", "approval.request"].includes(kind)) {
    const offered = strings(payload.choices).filter((choice): choice is AssistantApprovalChoice => ["once", "session", "always", "deny"].includes(choice));
    return { ...next, status: "awaiting_approval", approval: { id: stringValue(payload, "approval_id", "id"), summary: stringValue(payload, "summary", "description", "command") || "该动作需要批准", choices: offered.length ? offered : ["once", "session", "deny"] } };
  }
  if (kind === "approval.resolved") return { ...next, status: "running", approval: null };
  if (kind === "clarify.requested") return { ...next, status: "awaiting_clarification", clarification: { id: stringValue(payload, "clarification_id", "clarify_id", "id"), question: stringValue(payload, "question", "prompt", "text") || "助理需要补充信息", choices: strings(payload.choices_offered ?? payload.choices) } };
  if (kind === "clarify.resolved") return { ...next, status: "running", clarification: null };
  if (["run.completed", "done"].includes(kind)) return { ...next, status: "completed", text: next.text || stringValue(payload, "output", "text", "content"), approval: null, clarification: null };
  if (["run.failed", "error"].includes(kind)) return { ...next, status: "failed", error: stringValue(payload, "safe_message", "message", "error") || "助理运行失败" };
  if (["run.cancelled", "run.canceled"].includes(kind)) return { ...next, status: "cancelled" };
  return next;
}
