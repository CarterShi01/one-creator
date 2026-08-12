import { useCallback, useEffect, useRef, useState } from "react";
import type {
  AgentApprovalChoice,
  AgentMessageMode,
  AgentRun,
  AgentRunStartRequest,
  AgentStreamFrame,
} from "../../../contract/agent";
import {
  agentEventsUrl,
  approveAgentRun,
  cancelAgentRun,
  clarifyAgentRun,
  fetchAgentRun,
  messageAgentRun,
  startAgentRun,
} from "../api";
import {
  emptyAgentTurn,
  isTerminal,
  reduceEvent,
  type AgentTurnState,
} from "./runState";

export type AgentConnection = "idle" | "connecting" | "open" | "reconnecting" | "closed";
export type AgentControl = "cancel" | "approval" | "clarify" | "message";

/**
 * 一次 Agent run 的浏览器控制器。
 *
 * 事件是真相；本地状态只由 replay 折叠。浏览器断线时以最后 cursor 重开，而不是把 transport
 * error 当 run terminal。approval/clarify 只在服务端确认成功后才清卡，因此失败可以原地重试。
 */
export function useAgentRun() {
  const [state, setState] = useState<AgentTurnState>(() => emptyAgentTurn());
  const [busy, setBusy] = useState(false);
  const [connection, setConnection] = useState<AgentConnection>("idle");
  const [controlBusy, setControlBusy] = useState<AgentControl | null>(null);
  const [controlError, setControlError] = useState<string | null>(null);
  const sourceRef = useRef<EventSource | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const cursorRef = useRef<string | null>(null);
  const seenRef = useRef<Set<number>>(new Set());
  const activeRunRef = useRef<string | null>(null);
  const terminalRef = useRef(false);
  const listenRef = useRef<(runId: string, reconnect?: boolean) => void>(() => undefined);

  const closeSource = useCallback(() => {
    sourceRef.current?.close();
    sourceRef.current = null;
  }, []);

  const stopListening = useCallback(() => {
    closeSource();
    if (reconnectTimerRef.current != null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
  }, [closeSource]);

  useEffect(() => stopListening, [stopListening]);

  const listen = useCallback((runId: string, reconnect = false) => {
    if (activeRunRef.current !== runId || terminalRef.current) return;
    closeSource();
    setConnection(reconnect ? "reconnecting" : "connecting");
    const source = new EventSource(agentEventsUrl(runId, cursorRef.current));
    sourceRef.current = source;

    source.onopen = () => {
      if (sourceRef.current !== source) return;
      setConnection("open");
      setState((previous) => ({ ...previous, relayError: null }));
    };

    source.onmessage = (raw) => {
      if (sourceRef.current !== source || activeRunRef.current !== runId) return;
      let frame: AgentStreamFrame;
      try {
        frame = JSON.parse(raw.data) as AgentStreamFrame;
      } catch {
        return;
      }
      if (frame.kind === "relay-error") {
        setState((previous) => ({
          ...previous,
          relayError: { code: frame.code, message: frame.message },
        }));
        setBusy(false);
        setConnection("closed");
        stopListening();
        return;
      }
      if (frame.kind === "run") return;
      if (frame.cursor) cursorRef.current = frame.cursor;
      // 严禁在 React state updater 内改 seenRef：StrictMode 会试跑 updater 两次，
      // 第一次若已写 ref，第二次就会把所有事件误判成重复而丢掉。
      const fresh = frame.events.filter((event) => {
        if (seenRef.current.has(event.seq)) return false;
        seenRef.current.add(event.seq);
        return true;
      });
      let reachedTerminal = fresh.some((event) => event.terminal);
      setState((previous) => {
        let next = previous;
        for (const event of fresh) next = reduceEvent(next, event);
        if (frame.status) next = { ...next, status: frame.status };
        return next;
      });
      if (frame.status && isTerminal(frame.status)) reachedTerminal = true;
      if (reachedTerminal) terminalRef.current = true;
    };

    source.onerror = () => {
      if (sourceRef.current !== source) return;
      closeSource();
      if (terminalRef.current || activeRunRef.current !== runId) {
        setConnection("closed");
        return;
      }
      // EventSource 的内建重连无法更新 URL 上的 cursor，故显式重开并携带最新 cursor。
      setConnection("reconnecting");
      reconnectTimerRef.current = window.setTimeout(() => {
        reconnectTimerRef.current = null;
        listenRef.current(runId, true);
      }, 900);
    };
  }, [closeSource, stopListening]);

  useEffect(() => {
    listenRef.current = listen;
  }, [listen]);

  const prepare = useCallback((runId: string | null = null) => {
    stopListening();
    activeRunRef.current = runId;
    cursorRef.current = null;
    seenRef.current = new Set();
    terminalRef.current = false;
    setControlBusy(null);
    setControlError(null);
    setState(emptyAgentTurn(runId));
  }, [stopListening]);

  const start = useCallback(async (
    request: AgentRunStartRequest | string,
  ): Promise<AgentRun | null> => {
    prepare();
    setBusy(true);
    try {
      const run = await startAgentRun(typeof request === "string" ? { message: request } : request);
      if (!run.run_id) throw new Error("后台没有返回 run_id");
      activeRunRef.current = run.run_id;
      setState((previous) => ({ ...previous, runId: run.run_id, status: run.status }));
      listen(run.run_id);
      return run;
    } catch (error) {
      setState((previous) => ({
        ...previous,
        relayError: {
          code: "start-failed",
          message: error instanceof Error ? error.message : String(error),
        },
      }));
      setBusy(false);
      setConnection("closed");
      return null;
    }
  }, [listen, prepare]);

  /** 从事件头重放一个既有 run，用于刷新或切回 session 后恢复 transcript/pending 卡。 */
  const resume = useCallback(async (runId: string): Promise<boolean> => {
    prepare(runId);
    setBusy(true);
    try {
      const run = await fetchAgentRun(runId);
      if (!run.run_id) throw new Error("后台找不到这个 run");
      // 终态也从 cursor=null 重放；不能先置 terminal，否则 effect 会在正文到达前关流。
      setState((previous) => ({
        ...previous,
        runId,
        status: isTerminal(run.status) ? "queued" : run.status,
      }));
      listen(runId);
      return true;
    } catch (error) {
      setState((previous) => ({
        ...previous,
        relayError: {
          code: "resume-failed",
          message: error instanceof Error ? error.message : String(error),
        },
      }));
      setBusy(false);
      setConnection("closed");
      return false;
    }
  }, [listen, prepare]);

  const reset = useCallback(() => {
    prepare();
    setBusy(false);
    setConnection("idle");
  }, [prepare]);

  const runControl = useCallback(async <T,>(kind: AgentControl, operation: () => Promise<T>): Promise<boolean> => {
    setControlBusy(kind);
    setControlError(null);
    try {
      await operation();
      return true;
    } catch (error) {
      setControlError(error instanceof Error ? error.message : String(error));
      return false;
    } finally {
      setControlBusy(null);
    }
  }, []);

  const stop = useCallback(async (): Promise<boolean> => {
    if (!state.runId) return false;
    const ok = await runControl("cancel", () => cancelAgentRun(state.runId as string));
    if (ok) setState((previous) => ({ ...previous, status: "cancelling" }));
    return ok;
  }, [runControl, state.runId]);

  const approve = useCallback(async (choice: AgentApprovalChoice): Promise<boolean> => {
    if (!state.runId || !state.approval) return false;
    const { runId, approval } = state;
    const ok = await runControl("approval", () => approveAgentRun(runId, approval.id, choice));
    if (ok) setState((previous) => ({ ...previous, approval: null, status: "running" }));
    return ok;
  }, [runControl, state]);

  const clarify = useCallback(async (response: string): Promise<boolean> => {
    if (!state.runId || !state.clarify) return false;
    const { runId, clarify: ask } = state;
    const ok = await runControl("clarify", () => clarifyAgentRun(runId, ask.id, response));
    if (ok) setState((previous) => ({ ...previous, clarify: null, status: "running" }));
    return ok;
  }, [runControl, state]);

  const say = useCallback(async (message: string, mode: AgentMessageMode): Promise<boolean> => {
    if (!state.runId) return false;
    return runControl("message", () => messageAgentRun(state.runId as string, message, mode));
  }, [runControl, state.runId]);

  useEffect(() => {
    if (!isTerminal(state.status)) return;
    terminalRef.current = true;
    setBusy(false);
    setConnection("closed");
    stopListening();
  }, [state.status, stopListening]);

  return {
    state,
    busy,
    connection,
    controlBusy,
    controlError,
    start,
    resume,
    reset,
    stop,
    approve,
    clarify,
    say,
  };
}

export { isTerminal, reduceEvent } from "./runState";
export type { AgentTurnState, ToolCard } from "./runState";
