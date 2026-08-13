import type {
  AgentApprovalChoice,
  AgentEvent,
  AgentRunStatus,
} from "../../../contract/agent.js";
import { AGENT_TERMINAL_STATUS } from "../../../contract/agent.js";

/** 一张工具调用卡。参数/结果只作为不可信文本展示，从不注入 HTML。 */
export interface ToolCard {
  id: string;
  name: string;
  status: "running" | "done" | "failed";
  args?: string;
  output?: string;
}

/** Gateway 本次 approval 的完整可展示投影。choices 不是 Cockpit 自己的权限闭集。 */
export interface ApprovalAsk {
  id: string;
  summary: string;
  choices: AgentApprovalChoice[];
  command: string | null;
  description: string | null;
  patternKeys: string[];
  risk: string | null;
}

/** Hermes clarify 的完整 browser contract：任意候选项仍始终允许 Other/自由文本。 */
export interface ClarifyAsk {
  id: string;
  question: string;
  choices: string[];
  inputMode: string | null;
}

export interface UsageSummary {
  inputTokens: number | null;
  outputTokens: number | null;
  totalTokens: number | null;
  cost: number | null;
  raw: Record<string, unknown>;
  final: boolean;
}

export interface AgentTurnState {
  runId: string | null;
  status: AgentRunStatus;
  text: string;
  reasoning: string;
  progress: string | null;
  title: string | null;
  usage: UsageSummary | null;
  tools: ToolCard[];
  approval: ApprovalAsk | null;
  clarify: ClarifyAsk | null;
  error: string | null;
  relayError: { code: string; message: string } | null;
  unknownEvents: number;
}

export function emptyAgentTurn(runId: string | null = null): AgentTurnState {
  return {
    runId,
    status: "queued",
    text: "",
    reasoning: "",
    progress: null,
    title: null,
    usage: null,
    tools: [],
    approval: null,
    clarify: null,
    error: null,
    relayError: null,
    unknownEvents: 0,
  };
}

function textOf(payload: Record<string, unknown>): string {
  for (const key of ["delta", "text", "content", "message", "output"]) {
    const value = payload[key];
    if (typeof value === "string") return value;
  }
  return "";
}

function idOf(payload: Record<string, unknown>, ...keys: string[]): string {
  for (const key of keys) {
    const value = payload[key];
    if (typeof value === "string" && value) return value;
  }
  return "";
}

function displayOf(value: unknown): string | undefined {
  if (typeof value === "string") return value;
  if (value == null) return undefined;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function stringList(raw: unknown, maxItems = 24, maxChars = 500): string[] {
  if (!Array.isArray(raw)) return [];
  const values: string[] = [];
  for (const item of raw) {
    if (typeof item !== "string") continue;
    const value = item.trim();
    if (!value || value.length > maxChars || values.includes(value)) continue;
    values.push(value);
    if (values.length >= maxItems) break;
  }
  return values;
}

function finiteNumber(payload: Record<string, unknown>, ...keys: string[]): number | null {
  for (const key of keys) {
    const value = payload[key];
    if (typeof value === "number" && Number.isFinite(value)) return value;
  }
  return null;
}

function usageOf(payload: Record<string, unknown>, final: boolean): UsageSummary {
  return {
    inputTokens: finiteNumber(payload, "input_tokens", "prompt_tokens", "input"),
    outputTokens: finiteNumber(payload, "output_tokens", "completion_tokens", "output"),
    totalTokens: finiteNumber(payload, "total_tokens", "tokens", "total"),
    cost: finiteNumber(payload, "cost", "total_cost", "cost_usd"),
    raw: payload,
    final,
  };
}

/** 把一条 Gateway 事件折叠成可渲染状态；纯函数使 replay 与 fixtures 共用同一语义。 */
export function reduceEvent(state: AgentTurnState, event: AgentEvent): AgentTurnState {
  const payload = event.payload ?? {};
  if (event.unknown) return { ...state, unknownEvents: state.unknownEvents + 1 };

  switch (event.type) {
    case "token.delta":
    case "message.delta":
      return { ...state, text: state.text + textOf(payload) };
    case "reasoning.delta":
      return { ...state, reasoning: state.reasoning + textOf(payload) };
    case "reasoning.done":
    case "reasoning.available":
      return { ...state, reasoning: textOf(payload) || state.reasoning };
    case "progress":
      return { ...state, progress: textOf(payload) || state.progress };
    case "title.updated":
      return { ...state, title: idOf(payload, "title", "text") || state.title };
    case "usage.updated":
      return { ...state, usage: usageOf(payload, false) };
    case "usage.final":
      return { ...state, usage: usageOf(payload, true) };
    case "run.started":
    case "status": {
      const status = typeof payload.status === "string"
        ? payload.status as AgentRunStatus
        : state.status;
      return { ...state, status };
    }
    case "tool.started": {
      const id = idOf(payload, "tool_call_id", "id") || `tool-${state.tools.length}`;
      const card: ToolCard = {
        id,
        name: idOf(payload, "name", "tool") || "tool",
        status: "running",
        args: displayOf(payload.arguments ?? payload.args ?? payload.input),
      };
      const found = state.tools.some((item) => item.id === id);
      return {
        ...state,
        tools: found
          ? state.tools.map((item) => item.id === id ? { ...item, ...card } : item)
          : [...state.tools, card],
      };
    }
    case "tool.updated":
    case "tool.done":
    case "tool.completed": {
      const name = idOf(payload, "name", "tool") || "tool";
      const id = idOf(payload, "tool_call_id", "id")
        || state.tools.find((card) => card.status === "running" && card.name === name)?.id
        || name
        || `tool-${state.tools.length}`;
      const done = event.type === "tool.done" || event.type === "tool.completed";
      const failed = done && (payload.error === true || payload.status === "error" || payload.status === "failed");
      const output = displayOf(payload.output ?? payload.result ?? payload.error_message)
        ?? textOf(payload)
        ?? undefined;
      const found = state.tools.some((card) => card.id === id);
      if (!found) {
        return {
          ...state,
          tools: [...state.tools, {
            id,
            name,
            status: done ? (failed ? "failed" : "done") : "running",
            args: displayOf(payload.arguments ?? payload.args ?? payload.input),
            output,
          }],
        };
      }
      return {
        ...state,
        tools: state.tools.map((card) => card.id !== id ? card : {
          ...card,
          status: done ? (failed ? "failed" : "done") : "running",
          args: card.args ?? displayOf(payload.arguments ?? payload.args ?? payload.input),
          output: output ? `${card.output ?? ""}${output}` : card.output,
        }),
      };
    }
    case "approval.requested": {
      const offered = stringList(payload.choices, 16, 64);
      const patternKeys = stringList(
        payload.pattern_keys ?? (payload.pattern_key ? [payload.pattern_key] : []),
        32,
        500,
      );
      const command = idOf(payload, "command") || null;
      const description = idOf(payload, "description") || null;
      return {
        ...state,
        status: "awaiting_approval",
        approval: {
          id: idOf(payload, "approval_id", "id"),
          summary: idOf(payload, "summary", "description", "command") || "该动作需要你批准",
          // 旧 Gateway 没发 choices 时维持兼容；只要明确发了，便一个不增、一个不删。
          choices: offered.length ? offered : ["once", "session", "always", "deny"],
          command,
          description,
          patternKeys,
          risk: idOf(payload, "risk", "risk_level", "risk_summary") || null,
        },
      };
    }
    case "approval.resolved":
      return { ...state, approval: null, status: "running" };
    case "clarify.requested": {
      const choices = stringList(payload.choices_offered ?? payload.choices);
      return {
        ...state,
        status: "awaiting_clarify",
        clarify: {
          id: idOf(payload, "clarify_id", "id"),
          question: idOf(payload, "question", "prompt", "text") || "后台需要你补充一句",
          choices,
          inputMode: idOf(payload, "input_mode", "mode") || null,
        },
      };
    }
    case "clarify.resolved":
      return { ...state, clarify: null, status: "running" };
    case "error":
    case "run.failed":
      return {
        ...state,
        status: "failed",
        error: idOf(payload, "safe_message", "message", "error") || "后台运行失败",
      };
    case "done":
    case "run.completed":
      return {
        ...state,
        text: state.text || textOf({ text: payload.output }),
        approval: null,
        clarify: null,
        status: typeof payload.status === "string" ? payload.status as AgentRunStatus : "completed",
      };
    case "run.cancelled":
    case "run.canceled":
      return { ...state, approval: null, clarify: null, status: "cancelled" };
    case "message.raw":
      return { ...state, unknownEvents: state.unknownEvents + 1 };
    default:
      return state;
  }
}

export function isTerminal(status: AgentRunStatus): boolean {
  return (AGENT_TERMINAL_STATUS as readonly string[]).includes(status);
}
