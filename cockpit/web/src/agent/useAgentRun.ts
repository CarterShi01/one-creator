import { useCallback, useEffect, useRef, useState } from "react";
import type {
  AgentApprovalChoice,
  AgentEvent,
  AgentMessageMode,
  AgentRunStatus,
  AgentStreamFrame,
} from "../../../contract/agent";
import { AGENT_TERMINAL_STATUS } from "../../../contract/agent";
import {
  agentEventsUrl,
  approveAgentRun,
  cancelAgentRun,
  clarifyAgentRun,
  messageAgentRun,
  startAgentRun,
} from "../api";

/**
 * 一次 agent run 的前端状态机 —— 把上游事件流折叠成可渲染的一轮对话。
 *
 * 设计取向(`one-creator/docs/design/agent-relay.md`):
 * · **事件是真相,这里只是折叠** —— 不缓存"我以为的状态",全部从事件推;
 * · **至少一次投递** —— 按 `seq` 去重(panel 去过一次,这里再去一次);
 * · **断线带 cursor 续传** —— 不从头重放,否则正文会翻倍;
 * · **中继失败 ≠ run 失败** —— 四种失败分开报,不糊成"出错了"。
 */

export interface ToolCard {
  id: string;
  name: string;
  status: "running" | "done" | "failed";
  args?: string;
  output?: string;
}

export interface ApprovalAsk {
  id: string;
  summary: string;
  choices: AgentApprovalChoice[];
}

export interface ClarifyAsk {
  id: string;
  question: string;
}

export interface AgentTurnState {
  runId: string | null;
  status: AgentRunStatus;
  /** 累积的 `token.delta`。 */
  text: string;
  reasoning: string;
  progress: string | null;
  tools: ToolCard[];
  approval: ApprovalAsk | null;
  clarify: ClarifyAsk | null;
  /** run 自身失败(上游 `error` 事件的 safe_message)。 */
  error: string | null;
  /** **中继**失败 —— 没配 / key 空 / 够不到。与 `error` 是两回事。 */
  relayError: { code: string; message: string } | null;
  unknownEvents: number;
}

const EMPTY: AgentTurnState = {
  runId: null, status: "queued", text: "", reasoning: "", progress: null,
  tools: [], approval: null, clarify: null, error: null, relayError: null, unknownEvents: 0,
};

/**
 * 从 payload 里取一段文本。
 *
 * ★ 刻意接受多个键名:上游 RFC 只说了「delta text」,没钉死字段名,而这条链路
 * **至今没有跑过真 gateway**(探测单未回报)。宁可多认几个键,也不要因为猜错一个
 * 字段名就整条流白屏 —— 那种失败在生产上极难归因。
 */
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

/** 把一条事件折叠进状态。纯函数 —— 好测,也便于重放时重建。 */
export function reduceEvent(state: AgentTurnState, event: AgentEvent): AgentTurnState {
  const payload = event.payload ?? {};
  if (event.unknown) return { ...state, unknownEvents: state.unknownEvents + 1 };

  switch (event.type) {
    // `message.delta` = 实际部署的 Gateway 对 `token.delta` 的叫法(核心机实测)。
    // 两套词汇都认 —— 与私域 `KNOWN_TYPES` 同一决定,不在这里发明第三套。
    case "token.delta":
    case "message.delta":
      return { ...state, text: state.text + textOf(payload) };
    case "reasoning.delta":
      return { ...state, reasoning: state.reasoning + textOf(payload) };
    // `reasoning.available` 给的是**整段**(不是增量),故赋值而非累加 ——
    // 累加会在它重放时把同一段思考翻倍(事件保证至少一次)。
    case "reasoning.done":
    case "reasoning.available":
      return { ...state, reasoning: textOf(payload) || state.reasoning };
    case "progress":
      return { ...state, progress: textOf(payload) || state.progress };
    case "run.started":
    case "status": {
      const next = typeof payload.status === "string" ? payload.status as AgentRunStatus : state.status;
      return { ...state, status: next };
    }
    case "tool.started": {
      const id = idOf(payload, "tool_call_id", "id") || `tool-${state.tools.length}`;
      const card: ToolCard = {
        id,
        name: idOf(payload, "name", "tool") || "tool",
        status: "running",
        args: typeof payload.arguments === "string" ? payload.arguments : undefined,
      };
      return { ...state, tools: [...state.tools, card] };
    }
    case "tool.updated":
    case "tool.done":
    case "tool.completed": {
      const name = idOf(payload, "name", "tool") || "tool";
      const rawId = idOf(payload, "tool_call_id", "id");
      const id = rawId
        || state.tools.find((card) => card.status === "running" && card.name === name)?.id
        || name
        || `tool-${state.tools.length}`;
      const done = event.type === "tool.done" || event.type === "tool.completed";
      const failed = done && (payload.error === true || payload.status === "error");
      const existing = state.tools.some((card) => card.id === id);
      if (!existing) {
        return {
          ...state,
          tools: [...state.tools, {
            id,
            name,
            status: done ? (failed ? "failed" : "done") : "running",
            output: textOf(payload) || undefined,
          }],
        };
      }
      return {
        ...state,
        tools: state.tools.map((card) => card.id !== id ? card : {
          ...card,
          status: done ? (failed ? "failed" : "done") : "running",
          output: (card.output ?? "") + textOf(payload),
        }),
      };
    }
    case "approval.requested": {
      const choices = Array.isArray(payload.choices)
        ? payload.choices.filter((c): c is AgentApprovalChoice =>
            c === "once" || c === "session" || c === "deny")
        : [];
      return {
        ...state,
        status: "awaiting_approval",
        approval: {
          id: idOf(payload, "approval_id", "id"),
          summary: idOf(payload, "summary", "command", "description") || "该动作需要你批准",
          // 上游可能给 `always`,已在 panel/brain-mcp 两处剥掉;这里兜第三次。
          choices: choices.length ? choices : ["once", "session", "deny"],
        },
      };
    }
    case "approval.resolved":
      return { ...state, approval: null, status: "running" };
    case "clarify.requested":
      return {
        ...state,
        status: "awaiting_clarify",
        clarify: {
          id: idOf(payload, "clarify_id", "id"),
          question: idOf(payload, "question", "prompt", "text") || "后台需要你补充一句",
        },
      };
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
        // ★ `run.completed` 带 `output` = 本轮全文。**只在正文仍为空时**用它兜底 ——
        //   正常情况下文字已由 message.delta 累加完,再拼一次就是整段翻倍。
        //   这一路兜的是"Gateway 只发终帧、不发增量"的情形,那时不兜就是白屏。
        text: state.text || textOf({ text: payload.output }),
        status: typeof payload.status === "string" ? payload.status as AgentRunStatus : "completed",
      };
    case "run.cancelled":
    case "run.canceled":
      return { ...state, status: "cancelled" };
    // `message.raw` 是私域 `_events_from_sse` 对**解析不了的帧**的兜底包装。
    // 它在 KNOWN_TYPES 里 → 不会被打 `unknown`,若在这里静默 default 掉,
    // 就又回到"看上去是绿的"那种失明。计进可见计数器。
    case "message.raw":
      return { ...state, unknownEvents: state.unknownEvents + 1 };
    default:
      return state;
  }
}

export function isTerminal(status: AgentRunStatus): boolean {
  return (AGENT_TERMINAL_STATUS as readonly string[]).includes(status);
}

export function useAgentRun() {
  const [state, setState] = useState<AgentTurnState>(EMPTY);
  const [busy, setBusy] = useState(false);
  const sourceRef = useRef<EventSource | null>(null);
  const cursorRef = useRef<string | null>(null);
  const seenRef = useRef<Set<number>>(new Set());

  const close = useCallback(() => {
    sourceRef.current?.close();
    sourceRef.current = null;
  }, []);

  useEffect(() => close, [close]);

  const listen = useCallback((runId: string) => {
    close();
    const source = new EventSource(agentEventsUrl(runId, cursorRef.current));
    sourceRef.current = source;
    source.onmessage = (raw) => {
      let frame: AgentStreamFrame;
      try {
        frame = JSON.parse(raw.data) as AgentStreamFrame;
      } catch {
        return;   // 坏帧丢弃,不炸整条流
      }
      if (frame.kind === "relay-error") {
        setState((prev) => ({ ...prev, relayError: { code: frame.code, message: frame.message } }));
        setBusy(false);
        close();
        return;
      }
      if (frame.kind !== "events") return;
      if (frame.cursor) cursorRef.current = frame.cursor;
      setState((prev) => {
        let next = prev;
        for (const event of frame.events) {
          // ★ 至少一次投递 —— 按 seq 去重。漏了这条,重连后正文会翻倍。
          if (seenRef.current.has(event.seq)) continue;
          seenRef.current.add(event.seq);
          next = reduceEvent(next, event);
        }
        if (frame.status) next = { ...next, status: frame.status };
        return next;
      });
    };
    source.onerror = () => {
      // EventSource 自带重连;带着 cursor 重开,不从头重放。
      close();
      setBusy(false);
    };
  }, [close]);

  const start = useCallback(async (message: string) => {
    setBusy(true);
    cursorRef.current = null;
    seenRef.current = new Set();
    setState({ ...EMPTY, status: "queued" });
    try {
      const run = await startAgentRun({ message });
      if (!run.run_id) throw new Error("后台没有返回 run_id");
      setState((prev) => ({ ...prev, runId: run.run_id, status: run.status }));
      listen(run.run_id);
    } catch (error) {
      setState((prev) => ({
        ...prev,
        relayError: {
          code: "start-failed",
          message: error instanceof Error ? error.message : String(error),
        },
      }));
      setBusy(false);
    }
  }, [listen]);

  const stop = useCallback(async () => {
    if (!state.runId) return;
    await cancelAgentRun(state.runId).catch(() => undefined);
    setState((prev) => ({ ...prev, status: "cancelling" }));
  }, [state.runId]);

  const approve = useCallback(async (choice: AgentApprovalChoice) => {
    if (!state.runId || !state.approval) return;
    await approveAgentRun(state.runId, state.approval.id, choice);
    setState((prev) => ({ ...prev, approval: null, status: "running" }));
  }, [state.runId, state.approval]);

  const clarify = useCallback(async (response: string) => {
    if (!state.runId || !state.clarify) return;
    await clarifyAgentRun(state.runId, state.clarify.id, response);
    setState((prev) => ({ ...prev, clarify: null, status: "running" }));
  }, [state.runId, state.clarify]);

  const say = useCallback(async (message: string, mode: AgentMessageMode) => {
    if (!state.runId) return;
    await messageAgentRun(state.runId, message, mode);
  }, [state.runId]);

  useEffect(() => {
    if (isTerminal(state.status)) {
      setBusy(false);
      close();
    }
  }, [state.status, close]);

  return { state, busy, start, stop, approve, clarify, say };
}
