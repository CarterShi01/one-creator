import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bot, Check, CircleStop, MessageSquarePlus, Send, TriangleAlert, Wrench } from "lucide-react";
import type {
  AssistantApprovalChoice,
  AssistantRun,
  AssistantSession,
} from "../../../contract/assistant";
import type { ActionFlowDescriptor } from "../../../contract/action-flow";
import {
  ApiError,
  approveAssistantRun,
  clarifyAssistantRun,
  fetchAssistantRun,
  fetchAssistantSession,
  fetchAssistantSessions,
  fetchActionFlows,
  messageAssistantRun,
  startAssistantTurn,
  stopAssistantRun,
  streamAssistantEvents,
} from "../api";
import { useParam } from "../url";
import { CaptureCanvas } from "./ActionDomain";
import { RefLink } from "./RefLink";
import {
  emptyAssistantTurn,
  isAssistantTerminal,
  reduceAssistantEvent,
  type AssistantTurnState,
} from "../assistant/state";

interface TranscriptItem {
  role: "user" | "assistant";
  text: string;
}

const TOOL_STAGE_LABEL = {
  discover: "发现 OC 能力入口",
  open: "打开 OC 上下文",
  invoke: "读取或执行 OC 能力",
  tool: "执行工具",
} as const;

const TOOL_STATUS_LABEL = {
  running: "进行中",
  done: "已完成",
  failed: "失败",
} as const;

function object(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

function textContent(value: unknown): string {
  if (typeof value === "string") return value;
  if (!Array.isArray(value)) return "";
  return value.map((part) => {
    if (typeof part === "string") return part;
    const row = object(part);
    return typeof row?.text === "string" ? row.text : "";
  }).filter(Boolean).join("\n");
}

function sessionsOf(value: Record<string, unknown>): AssistantSession[] {
  const direct = value.sessions;
  const nested = object(direct);
  const rows = Array.isArray(direct) ? direct
    : Array.isArray(nested?.sessions) ? nested.sessions
      : Array.isArray(nested?.data) ? nested.data : [];
  return rows.map(object).filter((row): row is Record<string, unknown> => row !== null)
    .map((row) => ({
      ...row,
      id: String(row.id ?? row.session_id ?? ""),
      title: typeof row.title === "string" ? row.title : null,
      preview: typeof row.preview === "string" ? row.preview : null,
    })).filter((row) => row.id);
}

function transcriptOf(value: Record<string, unknown>): TranscriptItem[] {
  const wrapped = object(value.session);
  const root = object(wrapped?.session) ?? wrapped ?? value;
  const rows = Array.isArray(root.messages) ? root.messages
    : Array.isArray(root.history) ? root.history : [];
  return rows.map(object).filter((row): row is Record<string, unknown> => row !== null)
    .filter((row) => row.role === "user" || row.role === "assistant")
    .map((row) => ({
      role: row.role as TranscriptItem["role"],
      text: textContent(row.content ?? row.text ?? row.message),
    })).filter((row) => row.text);
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return "助理当前只对创始人开放；系统不会把其他账户提升为 Resident 的权限。";
  }
  return error instanceof Error ? error.message : String(error);
}

const CHOICE_LABEL: Record<AssistantApprovalChoice, string> = {
  once: "仅这次", session: "本会话", always: "始终允许", deny: "拒绝",
};

export function AssistantChat({
  actionTargetRef,
  onLaunchProject,
}: {
  actionTargetRef?: string;
  onLaunchProject?: () => void;
}) {
  const [sessionId, setSessionId] = useParam("assistant_session", { replace: false });
  const [sessions, setSessions] = useState<AssistantSession[]>([]);
  const [history, setHistory] = useState<TranscriptItem[]>([]);
  const [turn, setTurn] = useState<AssistantTurnState>(() => emptyAssistantTurn());
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [quickActions, setQuickActions] = useState<ActionFlowDescriptor[]>([]);
  const [captureOpen, setCaptureOpen] = useState(false);
  const streamRef = useRef<AbortController | null>(null);
  const initialSessionResolved = useRef(false);

  const reloadSessions = useCallback(async () => {
    try {
      setSessions(sessionsOf(await fetchAssistantSessions()));
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }, []);

  useEffect(() => { void reloadSessions(); }, [reloadSessions]);
  useEffect(() => {
    if (initialSessionResolved.current || sessions.length === 0) return;
    initialSessionResolved.current = true;
    if (!sessionId) setSessionId(sessions[0].id);
  }, [sessions, sessionId, setSessionId]);
  useEffect(() => {
    let alive = true;
    fetchActionFlows("assistant")
      .then((value) => { if (alive) setQuickActions(value.flows); })
      .catch(() => { if (alive) setQuickActions([]); });
    return () => { alive = false; };
  }, []);
  useEffect(() => () => streamRef.current?.abort(), []);

  useEffect(() => {
    let cancelled = false;
    if (!sessionId) {
      setHistory([]);
      setLoadingHistory(false);
      return () => { cancelled = true; };
    }
    setLoadingHistory(true);
    fetchAssistantSession(sessionId)
      .then((value) => { if (!cancelled) setHistory(transcriptOf(value)); })
      .catch((reason) => { if (!cancelled) setError(errorMessage(reason)); })
      .finally(() => { if (!cancelled) setLoadingHistory(false); });
    return () => { cancelled = true; };
  }, [sessionId]);

  const listen = useCallback(async (run: AssistantRun) => {
    streamRef.current?.abort();
    const controller = new AbortController();
    streamRef.current = controller;
    setBusy(true);
    try {
      let cursor = run.last_event_id ?? null;
      for (let attempt = 0; attempt < 3 && !controller.signal.aborted; attempt += 1) {
        try {
          await streamAssistantEvents(run.run_id, {
            signal: controller.signal,
            cursor,
            onEvent: (event) => {
              cursor = typeof event.event_id === "string"
                ? event.event_id : typeof event.id === "string" ? event.id : cursor;
              setTurn((current) => reduceAssistantEvent(current, event));
            },
          });
        } catch (reason) {
          if (controller.signal.aborted) return;
          if (attempt === 2) throw reason;
          await new Promise((resolve) => window.setTimeout(resolve, 400));
          continue;
        }
        if (controller.signal.aborted) return;
        const current = await fetchAssistantRun(run.run_id);
        if (isAssistantTerminal(String(current.status))) {
          const nativeSession = await fetchAssistantSession(run.session_id);
          setHistory(transcriptOf(nativeSession));
          setTurn((state) => ({
            ...state,
            status: current.status,
          }));
          await reloadSessions();
          return;
        }
        setTurn((state) => ({ ...state, status: current.status }));
        if (attempt < 2) await new Promise((resolve) => window.setTimeout(resolve, 400));
      }
      if (!controller.signal.aborted) throw new Error("助理事件流已中断，请稍后重试");
    } catch (reason) {
      if (!controller.signal.aborted) setError(errorMessage(reason));
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }, [reloadSessions]);

  const send = async () => {
    const message = draft.trim();
    if (!message) return;
    setDraft("");
    setError(null);
    setHistory((items) => [...items, { role: "user", text: message }]);
    if (turn.runId && !isAssistantTerminal(String(turn.status))) {
      try {
        await messageAssistantRun(turn.runId, message, "queue");
      } catch (reason) {
        setError(errorMessage(reason));
      }
      return;
    }
    setBusy(true);
    try {
      const run = await startAssistantTurn({
        message,
        ...(sessionId ? { session_id: sessionId } : {}),
        ...(actionTargetRef ? { action_target_ref: actionTargetRef } : {}),
      });
      if (!sessionId) setSessionId(run.session_id);
      setTurn({
        ...emptyAssistantTurn(run.run_id, run.session_id),
        status: run.status,
        lastEventId: run.last_event_id ?? null,
      });
      void listen(run);
      void reloadSessions();
    } catch (reason) {
      setBusy(false);
      setError(errorMessage(reason));
    }
  };

  const answerApproval = async (choice: AssistantApprovalChoice) => {
    if (!turn.runId || !turn.approval) return;
    try {
      await approveAssistantRun(turn.runId, turn.approval.id, choice);
      setTurn((value) => ({ ...value, approval: null, status: "running" }));
    } catch (reason) { setError(errorMessage(reason)); }
  };

  const answerClarification = async (response: string) => {
    if (!turn.runId || !turn.clarification || !response.trim()) return;
    try {
      await clarifyAssistantRun(turn.runId, turn.clarification.id, response.trim());
      setTurn((value) => ({ ...value, clarification: null, status: "running" }));
    } catch (reason) { setError(errorMessage(reason)); }
  };

  const stop = async () => {
    if (!turn.runId) return;
    try {
      await stopAssistantRun(turn.runId);
      setTurn((value) => ({ ...value, status: "cancelling" }));
    } catch (reason) { setError(errorMessage(reason)); }
  };

  const visibleTranscript = useMemo(() => {
    const nativeTail = history.at(-1);
    const streamAlreadyPersisted = nativeTail?.role === "assistant"
      && nativeTail.text === turn.text;
    return [
      ...history,
      ...(turn.text && !streamAlreadyPersisted
        ? [{ role: "assistant" as const, text: turn.text }] : []),
    ];
  }, [history, turn.text]);

  return (
    <div className="grid min-h-[32rem] grid-cols-[minmax(10rem,15rem)_minmax(0,1fr)] overflow-hidden rounded-xl border max-[760px]:grid-cols-1"
      style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
      <aside className="border-r p-3 max-[760px]:border-r-0 max-[760px]:border-b" style={{ borderColor: "var(--line)" }}>
        <button type="button" className="oc-btn mb-3 w-full justify-center" onClick={() => {
          streamRef.current?.abort(); setSessionId(""); setHistory([]); setLoadingHistory(false);
          setTurn(emptyAssistantTurn()); setError(null);
        }}><MessageSquarePlus size={14} aria-hidden />新会话</button>
        <div className="grid max-h-[28rem] gap-1 overflow-auto" aria-label="Hermes 会话">
          {sessions.map((session) => (
            <button key={session.id} type="button" onClick={() => {
              streamRef.current?.abort(); setTurn(emptyAssistantTurn()); setSessionId(session.id);
            }} className="rounded-lg px-2 py-2 text-left text-xs"
              style={{ background: session.id === sessionId ? "var(--accent-ghost)" : "transparent", color: "var(--ink-dim)" }}>
              <span className="block truncate font-medium">{session.title || "Hermes 会话"}</span>
              {session.preview && <span className="mt-0.5 block truncate text-[10px]" style={{ color: "var(--ink-dim)" }}>{session.preview}</span>}
              <span className="mono mt-1 block truncate text-[9px]" style={{ color: "var(--ink-dim)" }}>
                {session.id}{session.updated_at ? ` · ${new Date(session.updated_at).toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" })}` : ""}
              </span>
            </button>
          ))}
          {!sessions.length && <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>还没有 Resident 会话。</p>}
        </div>
      </aside>

      <section className="flex min-h-[32rem] min-w-0 flex-col" aria-label="Resident Hermes 对话">
        <header className="flex items-center justify-between gap-3 border-b px-4 py-3" style={{ borderColor: "var(--line)" }}>
          <div className="min-w-0">
            <p className="m-0 flex items-center gap-2 text-sm font-semibold"><Bot size={15} aria-hidden />Resident Hermes</p>
            <p className="m-0 mt-1 truncate text-[11px]" style={{ color: "var(--muted)" }}>
              普通原生 Session · 通过 OC MCP 使用业务知识与操作能力
            </p>
            {actionTargetRef && <div className="mt-1 text-[11px]">
              <RefLink refItem={{ label: "当前行动对象", href: actionTargetRef }} />
            </div>}
          </div>
          <span className="oc-tag">{busy ? "正在处理" : sessionId ? "会话已连接" : "新会话"}</span>
        </header>

        {quickActions.length > 0 && <div className="flex flex-wrap gap-2 border-b px-4 py-2" aria-label="常用快捷方式" style={{ borderColor: "var(--line)" }}>
          {quickActions.map((flow) => <button key={flow.id} type="button" className="oc-btn" onClick={() => {
            if (flow.runtime === "agent") {
              setCaptureOpen(false);
              setDraft(flow.prompt ?? "");
            } else if (flow.id === "project.create") {
              setCaptureOpen(false);
              onLaunchProject?.();
            } else if (flow.direct_commit) {
              setCaptureOpen((open) => !open);
            }
          }}>{flow.label}</button>)}
        </div>}

        {captureOpen && <div className="border-b p-3" style={{ borderColor: "var(--line)" }}>
          <CaptureCanvas view="assistant" selection={actionTargetRef} onSeedConsumed={() => undefined} />
        </div>}

        <div className="min-h-0 flex-1 overflow-auto p-4" aria-live="polite">
          {loadingHistory && <p className="text-xs" style={{ color: "var(--muted)" }}>正在读取 Hermes 历史…</p>}
          {!loadingHistory && !visibleTranscript.length && (
            <div className="mx-auto mt-14 max-w-lg text-center">
              <Bot className="mx-auto mb-3" size={28} aria-hidden style={{ color: "var(--accent)" }} />
              <h2 className="m-0 text-base">有什么需要我替你处理？</h2>
              <p className="mt-2 text-xs leading-5" style={{ color: "var(--muted)" }}>
                我是常驻 Hermes。可以查询 OC、管理定期事项，也能调用已连接的工具；需要批准的动作会停下来等你。
              </p>
            </div>
          )}
          <div className="grid gap-3">
            {visibleTranscript.map((item, index) => (
              <div key={`${item.role}-${index}`} className={`max-w-[85%] rounded-xl px-3 py-2 text-sm leading-6 ${item.role === "user" ? "ml-auto" : "mr-auto"}`}
                style={{ background: item.role === "user" ? "var(--accent-ghost)" : "var(--surface)", color: "var(--ink)" }}>
                <div className="whitespace-pre-wrap break-words">{item.text}</div>
              </div>
            ))}
          </div>
          {turn.progress && <p className="mt-3 text-xs" style={{ color: "var(--muted)" }}>{turn.progress}</p>}
          {turn.reasoning && <details className="mt-3 rounded-lg border px-3 py-2 text-xs" style={{ borderColor: "var(--line)" }}>
            <summary className="cursor-pointer">推理过程</summary>
            <div className="mt-2 whitespace-pre-wrap break-words leading-5" style={{ color: "var(--ink-dim)" }}>{turn.reasoning}</div>
          </details>}
          {turn.tools.length > 0 && <div className="mt-3 grid gap-2">
            <p className="m-0 text-[11px] font-medium" style={{ color: "var(--muted)" }}>执行轨迹 · {turn.tools.length} 步</p>
            {turn.tools.map((tool) => <details key={tool.id} className="rounded-lg border px-3 py-2 text-xs" style={{ borderColor: "var(--line)" }}>
              <summary className="cursor-pointer"><Wrench size={12} className="mr-2 inline" aria-hidden />{TOOL_STAGE_LABEL[tool.stage]} · {TOOL_STATUS_LABEL[tool.status]}</summary>
              <p className="mono mb-0 mt-2 break-all text-[10px]" style={{ color: "var(--muted)" }}>{tool.name} · {tool.id}</p>
              {tool.args && <div className="mt-2">
                <p className="m-0 text-[10px]" style={{ color: "var(--muted)" }}>发送内容{tool.argsChars != null ? ` · ${tool.argsChars} 字符` : ""}{tool.argsTruncated ? " · 已截断" : ""}</p>
                <pre className="mt-1 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-md p-2" style={{ background: "var(--surface)" }}>{tool.args}</pre>
              </div>}
              {tool.output && <div className="mt-2">
                <p className="m-0 text-[10px]" style={{ color: "var(--muted)" }}>返回内容{tool.outputChars != null ? ` · ${tool.outputChars} 字符` : ""}{tool.outputTruncated ? " · 已截断" : ""}</p>
                <pre className="mt-1 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-md p-2" style={{ background: "var(--surface)" }}>{tool.output}</pre>
              </div>}
            </details>)}
          </div>}
          {turn.approval && <div className="mt-3 rounded-xl border p-3" role="region" aria-label="待批准" style={{ borderColor: "var(--warn)" }}>
            <p className="m-0 text-sm">{turn.approval.summary}</p>
            <div className="mt-2 flex flex-wrap gap-2">{turn.approval.choices.map((choice) => (
              <button type="button" className="oc-btn" key={choice} onClick={() => void answerApproval(choice)}>{CHOICE_LABEL[choice]}</button>
            ))}</div>
          </div>}
          {turn.clarification && <div className="mt-3 rounded-xl border p-3" role="region" aria-label="待澄清" style={{ borderColor: "var(--warn)" }}>
            <p className="m-0 text-sm">{turn.clarification.question}</p>
            <div className="mt-2 flex flex-wrap gap-2">{turn.clarification.choices.map((choice) => (
              <button type="button" className="oc-btn" key={choice} onClick={() => void answerClarification(choice)}>{choice}</button>
            ))}</div>
          </div>}
          {turn.usage != null && <p className="mt-2 text-right text-[10px]" style={{ color: "var(--muted)" }}>{turn.usage} tokens</p>}
          {(error || turn.error) && <div className="mt-3 flex items-start gap-2 rounded-lg border p-3 text-xs" role="alert" style={{ borderColor: "var(--warn)", color: "var(--warn)" }}>
            <TriangleAlert size={14} className="mt-0.5 flex-none" aria-hidden />{error || turn.error}
          </div>}
        </div>

        <footer className="border-t p-3" style={{ borderColor: "var(--line)" }}>
          <div className="flex items-end gap-2 rounded-xl border p-2" style={{ borderColor: "var(--line2)", background: "var(--surface)" }}>
            <textarea value={draft} onChange={(event) => setDraft(event.target.value)} maxLength={4000} rows={2}
              aria-label="给 Resident Hermes 发消息" placeholder={busy ? "输入补充消息，将排到当前轮之后…" : "问 OC 相关问题，或交代一件事…"}
              className="min-h-[44px] flex-1 resize-none border-0 bg-transparent p-1 text-sm outline-none"
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void send(); }
              }} />
            {busy && turn.runId && <button type="button" className="oc-icon-btn" onClick={() => void stop()} aria-label="停止"><CircleStop size={17} /></button>}
            <button type="button" className="oc-btn action-primary" disabled={!draft.trim()} onClick={() => void send()}>
              {busy ? <Check size={14} aria-hidden /> : <Send size={14} aria-hidden />}{busy ? "排队" : "发送"}
            </button>
          </div>
        </footer>
      </section>
    </div>
  );
}
