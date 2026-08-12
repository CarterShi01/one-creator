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
 * The frontend state machine for one agent run, folding an upstream event
 * stream into a renderable turn.
 *
 * Design stance: events are the truth and this only folds them — no
 * cached "what I think the state is," everything is derived from events;
 * delivery is at-least-once, deduplicated by seq (once in the panel,
 * again here); a disconnect resumes from a cursor rather than replaying
 * from scratch, which would double the body; and a relay failure is not
 * the same as a run failure — the four failure kinds are reported
 * separately, never collapsed into one generic error.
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
  /** Accumulated token deltas. */
  text: string;
  reasoning: string;
  progress: string | null;
  tools: ToolCard[];
  approval: ApprovalAsk | null;
  clarify: ClarifyAsk | null;
  /** The run itself failing, carrying the safe message from an upstream
  error event. */
  error: string | null;
  /** A relay failure — unconfigured, missing key, or unreachable. A
  different thing from a run error. */
  relayError: { code: string; message: string } | null;
  unknownEvents: number;
}

const EMPTY: AgentTurnState = {
  runId: null, status: "queued", text: "", reasoning: "", progress: null,
  tools: [], approval: null, clarify: null, error: null, relayError: null, unknownEvents: 0,
};

/**
 * Extracts a text delta from a payload.
 *
 * Deliberately accepts multiple key names: the upstream RFC specifies only
 * "delta text" without pinning down the exact field, and this path has
 * never yet run against a real gateway. Better to recognize a few extra
 * keys than to guess wrong on one field name and blank the whole stream —
 * that kind of failure is extremely hard to diagnose in production.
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

/** Folds one event into state. A pure function, easy to test and easy to
 rebuild during replay. */
export function reduceEvent(state: AgentTurnState, event: AgentEvent): AgentTurnState {
  const payload = event.payload ?? {};
  if (event.unknown) return { ...state, unknownEvents: state.unknownEvents + 1 };

  switch (event.type) {
    // the deployed gateway's own name for a token delta, observed in
    // testing. Both vocabularies are recognized, the same decision made on
    // the private side's known-types set — no third vocabulary invented here
    case "token.delta":
    case "message.delta":
      return { ...state, text: state.text + textOf(payload) };
    case "reasoning.delta":
      return { ...state, reasoning: state.reasoning + textOf(payload) };
    // this event carries the whole segment, not a delta, so it's assigned
    // rather than appended — appending would double the same reasoning on
    // replay, since delivery is only guaranteed at-least-once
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
          // upstream may send an always-approve option, already stripped on
          // both the panel and the private side; this is a third layer of
          // defense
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
        // the completion event's output field carries the whole turn's text,
        // used as a fallback only when the body is still empty — normally
        // the text has already been assembled from deltas, and using this
        // too would double it. This path exists for a gateway that only
        // sends a final frame with no deltas at all, where skipping the
        // fallback would blank the screen
        text: state.text || textOf({ text: payload.output }),
        status: typeof payload.status === "string" ? payload.status as AgentRunStatus : "completed",
      };
    case "run.cancelled":
    case "run.canceled":
      return { ...state, status: "cancelled" };
    // this is the private side's fallback wrapper for a frame it could not
    // parse. It is in the known-types set, so it is never marked unknown,
    // and silently falling into a default branch here would recreate the
    // same "looks fine but isn't" blindness — counted into a visible counter instead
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
        return;   // a bad frame is discarded, never crashes the whole stream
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
          // delivery is at-least-once, deduplicated by seq — miss this and a
          // reconnect doubles the body
          if (seenRef.current.has(event.seq)) continue;
          seenRef.current.add(event.seq);
          next = reduceEvent(next, event);
        }
        if (frame.status) next = { ...next, status: frame.status };
        return next;
      });
    };
    source.onerror = () => {
      // the event source reconnects on its own; resumes with a cursor
      // rather than replaying from scratch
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
