import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { AssistantApprovalChoice, AssistantRun, AssistantSession } from "@oc/contract/assistant";
import { assistantApi, streamAssistantEvents } from "@/query";
import { applyAssistantEvent, emptyTurn, terminal, type AssistantTimelineItem, type TurnState } from "@/surfaces/assistant/assistant-state";
import { useSpeechControls } from "@/surfaces/assistant/speech-controls";
import { useMobileContext } from "./mobile-context";

function asRecord(value: unknown): Record<string, unknown> | null { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null; }
function sessionsOf(value: Record<string, unknown> | undefined): AssistantSession[] {
  const direct = value?.sessions; const nested = asRecord(direct);
  const rows = Array.isArray(direct) ? direct : Array.isArray(nested?.sessions) ? nested.sessions : Array.isArray(nested?.data) ? nested.data : [];
  return rows.map(asRecord).filter((row): row is Record<string, unknown> => row !== null).map((row) => ({ ...row, id: String(row.id ?? row.session_id ?? ""), title: typeof row.title === "string" ? row.title : null, preview: typeof row.preview === "string" ? row.preview : null })).filter((row) => row.id);
}
function textOf(value: unknown): string {
  if (typeof value === "string") return value;
  if (!Array.isArray(value)) return "";
  return value.map((part) => typeof part === "string" ? part : typeof asRecord(part)?.text === "string" ? String(asRecord(part)?.text) : "").filter(Boolean).join("\n");
}
function historyOf(value: Record<string, unknown> | undefined): AssistantTimelineItem[] {
  const row = value?.session ?? value ?? {}; const raw = asRecord(row)?.messages ?? asRecord(row)?.timeline ?? [];
  if (!Array.isArray(raw)) return [];
  return raw.map(asRecord).filter((item): item is Record<string, unknown> => item !== null).map((item, index) => {
    const role: "assistant" | "user" = item.role === "assistant" ? "assistant" : "user";
    return { kind: "message" as const, id: String(item.id ?? item.message_id ?? `${role}:${index}`), role, text: textOf(item.content ?? item.text ?? item.message) };
  }).filter((item) => item.text);
}
function choiceFor(text: string): AssistantApprovalChoice | null {
  const normalized = text.replaceAll(/\s/g, "");
  if (["同意一次", "仅此一次", "once"].includes(normalized)) return "once";
  if (["本会话允许", "会话允许", "session"].includes(normalized)) return "session";
  if (["始终允许", "永久允许", "always"].includes(normalized)) return "always";
  if (["拒绝", "不同意", "deny"].includes(normalized)) return "deny";
  return null;
}

export function MobileResidentChatSurface() {
  const client = useQueryClient();
  const { pending, clearPending } = useMobileContext();
  const sessionsQuery = useQuery({ queryKey: ["mobile-next", "assistant", "sessions"] as const, queryFn: ({ signal }) => assistantApi.sessions(signal), staleTime: 10_000 });
  const sessions = sessionsOf(sessionsQuery.data);
  const [sessionId, setSessionId] = useState("");
  useEffect(() => { if (!sessionId && sessions[0]?.id) setSessionId(sessions[0].id); }, [sessionId, sessions]);
  const historyQuery = useQuery({ queryKey: ["mobile-next", "assistant", "session", sessionId] as const, queryFn: ({ signal }) => assistantApi.session(sessionId, signal), staleTime: 5_000, enabled: Boolean(sessionId) });
  const [turn, setTurn] = useState<TurnState>(() => emptyTurn());
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [network, setNetwork] = useState<"idle" | "streaming" | "interrupted">("idle");
  const [optimistic, setOptimistic] = useState<AssistantTimelineItem[]>([]);
  const controller = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const acceptTranscript = useCallback((text: string) => { setDraft((current) => current.trim() ? `${current.trimEnd()}\n${text}` : text); window.requestAnimationFrame(() => input.current?.focus()); }, []);
  const speech = useSpeechControls(acceptTranscript, setError, true);
  useEffect(() => () => controller.current?.abort(), []);
  const reload = useCallback(async (id: string) => { await Promise.all([client.invalidateQueries({ queryKey: ["mobile-next", "assistant", "sessions"] }), client.invalidateQueries({ queryKey: ["mobile-next", "assistant", "session", id] })]); }, [client]);
  const listen = useCallback(async (run: AssistantRun) => {
    controller.current?.abort(); const current = new AbortController(); controller.current = current;
    let cursor = run.last_event_id ?? null; setNetwork("streaming"); setError("");
    try {
      await streamAssistantEvents(run.run_id, cursor, current.signal, (event) => { cursor = typeof event.event_id === "string" ? event.event_id : cursor; setTurn((state) => applyAssistantEvent(state, event)); });
      if (current.signal.aborted) return;
      const latest = await assistantApi.run(run.run_id, current.signal);
      setTurn((state) => ({ ...state, status: latest.status, cursor: latest.last_event_id ?? state.cursor }));
      if (terminal(String(latest.status))) {
        setNetwork("idle");
        await reload(run.session_id);
      }
    } catch (caught) { if (!current.signal.aborted) { setNetwork("interrupted"); setError(caught instanceof Error ? caught.message : "对话连接中断"); } }
  }, [reload]);
  const submit = async () => {
    const message = draft.trim(); if (!message) return;
    if (turn.approval && turn.runId) {
      const choice = choiceFor(message);
      if (!choice) { setError("请明确输入“同意一次”“本会话允许”“始终允许”或“拒绝”。"); return; }
      setDraft(""); await assistantApi.approve(turn.runId, turn.approval.id, choice).then(() => setTurn((state) => ({ ...state, approval: null, status: "running" }))).catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "批准没有送达")); return;
    }
    if (turn.clarification && turn.runId) {
      setDraft(""); await assistantApi.clarify(turn.runId, turn.clarification.id, message).then(() => setTurn((state) => ({ ...state, clarification: null, status: "running" }))).catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "澄清没有送达")); return;
    }
    setDraft(""); setError(""); setOptimistic((items) => [...items, { kind: "message", id: `mobile:${Date.now()}`, role: "user", text: message }]);
    // A selected Cockpit object is a sticky conversation scope. In
    // particular, a Project Session must remain the exact target after the
    // first Resident turn finishes (and after a page refresh) so subsequent
    // mobile instructions cannot silently fall back to an unscoped chat.
    const contextRef = pending?.ref || undefined;
    if (turn.runId && !terminal(turn.status)) {
      await assistantApi.message(turn.runId, message, "queue", contextRef)
        .catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "补充消息没有送达")); return;
    }
    try {
      const run = await assistantApi.start(message, sessionId || undefined, contextRef);
      if (!sessionId) setSessionId(run.session_id);
      const next = { ...emptyTurn(run.run_id, String(run.status)), cursor: run.last_event_id ?? null }; setTurn(next); void listen(run);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "无法启动对话"); }
  };
  const history = historyOf(historyQuery.data);
  const timeline = useMemo(() => [...history, ...optimistic, ...turn.timeline].filter((item, index, all) => item.kind !== "message" || all.findIndex((candidate) => candidate.id === item.id) === index).slice(-100), [history, optimistic, turn.timeline]);
  const running = Boolean(turn.runId) && !terminal(turn.status);
  const placeholder = turn.approval ? "输入“同意一次”或“拒绝”…" : turn.clarification ? turn.clarification.question : speech.recording === "recording" ? "正在录音；松开后会转成文字…" : "问 OC，或交代一件事…";
  return <section className="oc-mobile-next__chat" aria-label="与 Resident Hermes 对话">
    <header className="oc-mobile-next__heading"><span>RESIDENT / CONTINUOUS</span><h1>聊天</h1><p>{network === "streaming" ? "正在处理" : network === "interrupted" ? "连接需要恢复" : sessionId ? "恢复最近的聊天" : "直接说你要处理什么"}</p></header>
    {pending ? <div className="oc-mobile-next__context"><span>当前现场</span><strong>{pending.label}</strong><button type="button" onClick={clearPending} aria-label="解除当前现场">×</button></div> : null}
    <div className="oc-mobile-next__transcript" aria-live="polite">{historyQuery.isPending ? <p>正在读取对话…</p> : null}{timeline.length ? timeline.map((item) => item.kind === "message" ? <article key={item.id} data-role={item.role}><small>{item.role === "assistant" ? "OC" : "你"}</small><p>{item.text}</p></article> : null) : <div className="oc-mobile-next__empty"><strong>有什么需要我替你处理？</strong><p>可以从一条消息、一个进行中的任务，或一句新的想法开始。</p></div>}{turn.progress ? <p className="oc-mobile-next__progress">{turn.progress}</p> : null}{turn.approval ? <p className="oc-mobile-next__interrupt"><strong>需要确认</strong>{turn.approval.summary}</p> : null}{turn.clarification ? <p className="oc-mobile-next__interrupt"><strong>需要补充</strong>{turn.clarification.question}</p> : null}{error ? <p className="oc-mobile-next__warning" role="alert">{error}</p> : null}</div>
    <footer className="oc-mobile-next__composer"><textarea ref={input} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event: KeyboardEvent<HTMLTextAreaElement>) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void submit(); } }} rows={3} maxLength={4000} placeholder={placeholder} aria-label="发送给 Resident Hermes" />
      <div><button type="button" className="oc-mobile-next__voice" disabled={!speech.available && speech.recording === "idle"} onPointerDown={(event) => { if (speech.recording === "idle") { event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId); void speech.startRecording(); } }} onPointerUp={(event) => { if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId); if (speech.recording === "recording") speech.stopRecording(); }} onPointerCancel={() => { if (speech.recording === "recording") speech.stopRecording(); }} onClick={(event) => { if (event.detail !== 0) return; if (speech.recording === "recording") speech.stopRecording(); else if (speech.recording === "idle") void speech.startRecording(); }}>{speech.recording === "recording" ? "松开结束" : speech.recording === "transcribing" ? "正在转写" : "按住说话"}</button>{running ? <button type="button" onClick={() => { if (turn.runId) void assistantApi.stop(turn.runId).catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "停止没有送达")); }}>停止</button> : null}<button type="button" className="oc-mobile-next__send" disabled={!draft.trim() || speech.recording !== "idle"} onClick={() => void submit()}>{turn.approval ? "确认" : turn.clarification ? "回复" : running ? "补充" : "发送"}</button></div>
    </footer>
  </section>;
}
