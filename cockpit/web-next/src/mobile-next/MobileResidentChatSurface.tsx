import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { AssistantApprovalChoice, AssistantRun, AssistantSession } from "@oc/contract/assistant";
import { assistantApi, streamAssistantEvents } from "@/query/assistant.api";
import { applyAssistantEvent, emptyTurn, terminal, type AssistantTimelineItem, type TurnState } from "@/surfaces/assistant/assistant-state";
import { useSpeechControls } from "@/surfaces/assistant/speech-controls";
import { useMobileContext } from "./mobile-context";

function asRecord(value: unknown): Record<string, unknown> | null { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null; }
function sessionsOf(value: Record<string, unknown> | undefined): AssistantSession[] {
  const direct = value?.sessions; const nested = asRecord(direct);
  const rows = Array.isArray(direct) ? direct : Array.isArray(nested?.sessions) ? nested.sessions : Array.isArray(nested?.data) ? nested.data : [];
  return rows.map(asRecord).filter((row): row is Record<string, unknown> => row !== null).map((row) => ({ ...row, id: String(row.id ?? row.session_id ?? ""), title: typeof row.title === "string" ? row.title : null, preview: typeof row.preview === "string" ? row.preview : null })).filter((row) => row.id);
}
function sessionTimestamp(session: AssistantSession): number {
  const value = session.updated_at;
  if (typeof value === "number") return value < 10_000_000_000 ? value * 1000 : value;
  if (typeof value !== "string") return 0;
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? 0 : parsed;
}
function sessionTitle(session: AssistantSession | undefined): string {
  return session?.title?.trim() || session?.preview?.trim() || "未命名对话";
}
function sessionTimeLabel(session: AssistantSession): string {
  const timestamp = sessionTimestamp(session);
  if (!timestamp) return "";
  const date = new Date(timestamp);
  const today = new Date();
  if (date.toDateString() === today.toDateString()) return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
  return date.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" });
}
function groupSessions(sessions: readonly AssistantSession[]): readonly { label: string; sessions: readonly AssistantSession[] }[] {
  const startOfToday = new Date(); startOfToday.setHours(0, 0, 0, 0);
  const sevenDaysAgo = startOfToday.valueOf() - 6 * 24 * 60 * 60 * 1000;
  const groups = new Map<string, AssistantSession[]>([["今天", []], ["过去 7 天", []], ["更早", []]]);
  sessions.forEach((session) => {
    const timestamp = sessionTimestamp(session);
    const label = timestamp >= startOfToday.valueOf() ? "今天" : timestamp >= sevenDaysAgo ? "过去 7 天" : "更早";
    groups.get(label)?.push(session);
  });
  return [...groups].map(([label, rows]) => ({ label, sessions: rows })).filter((group) => group.sessions.length);
}
function textOf(value: unknown): string {
  if (typeof value === "string") return value;
  if (!Array.isArray(value)) return "";
  return value.map((part) => typeof part === "string" ? part : typeof asRecord(part)?.text === "string" ? String(asRecord(part)?.text) : "").filter(Boolean).join("\n");
}
function historyOf(value: Record<string, unknown> | undefined): AssistantTimelineItem[] {
  const envelope = asRecord(value?.session) ?? value ?? {};
  const row = asRecord(envelope.session) ?? envelope;
  const raw = row.messages ?? row.timeline ?? [];
  if (!Array.isArray(raw)) return [];
  return raw.map(asRecord).filter((item): item is Record<string, unknown> => item !== null && (item.role === "assistant" || item.role === "user")).map((item, index) => {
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

function PlaybackGlyph({ state }: { readonly state: "idle" | "generating" | "ready" | "playing" | "paused" }) {
  if (state === "playing") {
    return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6v12M15 6v12" /></svg>;
  }
  return <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M4 9v6h4l5 4V5L8 9H4Z" />
    <path d="M16 9.5a4 4 0 0 1 0 5M18.5 6.5a8 8 0 0 1 0 11" />
  </svg>;
}

function HistoryGlyph() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10" /></svg>;
}

function NewChatGlyph() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>;
}

export function MobileResidentChatSurface() {
  const client = useQueryClient();
  const { pending, clearPending } = useMobileContext();
  const sessionsQuery = useQuery({ queryKey: ["mobile-next", "assistant", "sessions"] as const, queryFn: ({ signal }) => assistantApi.sessions(signal), staleTime: 10_000 });
  const sessions = useMemo(() => [...sessionsOf(sessionsQuery.data)].sort((left, right) => sessionTimestamp(right) - sessionTimestamp(left)), [sessionsQuery.data]);
  const [sessionId, setSessionId] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [sessionSearch, setSessionSearch] = useState("");
  const [composingNew, setComposingNew] = useState(false);
  const selectionInitialized = useRef(false);
  useEffect(() => {
    if (!sessionsQuery.isSuccess || selectionInitialized.current) return;
    selectionInitialized.current = true;
    if (sessions[0]?.id) setSessionId(sessions[0].id);
  }, [sessions, sessionsQuery.isSuccess]);
  const historyQuery = useQuery({ queryKey: ["mobile-next", "assistant", "session", sessionId] as const, queryFn: ({ signal }) => assistantApi.session(sessionId, signal), staleTime: 5_000, enabled: Boolean(sessionId) });
  const [turn, setTurn] = useState<TurnState>(() => emptyTurn());
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [network, setNetwork] = useState<"idle" | "streaming" | "interrupted">("idle");
  const [optimistic, setOptimistic] = useState<AssistantTimelineItem[]>([]);
  const controller = useRef<AbortController | null>(null);
  const startedSession = useRef("");
  const input = useRef<HTMLTextAreaElement | null>(null);
  const transcriptEnd = useRef<HTMLDivElement | null>(null);
  const historySearch = useRef<HTMLInputElement | null>(null);
  const acceptTranscript = useCallback((text: string) => { setDraft((current) => current.trim() ? `${current.trimEnd()}\n${text}` : text); window.requestAnimationFrame(() => input.current?.focus()); }, []);
  const speech = useSpeechControls(acceptTranscript, setError, true);
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    if (startedSession.current === sessionId) { startedSession.current = ""; return; }
    controller.current?.abort();
    setTurn(emptyTurn()); setOptimistic([]); setError(""); setNetwork("idle");
  }, [sessionId]);
  useEffect(() => {
    if (!historyOpen) return;
    const onKeyDown = (event: globalThis.KeyboardEvent) => { if (event.key === "Escape") setHistoryOpen(false); };
    window.addEventListener("keydown", onKeyDown);
    window.requestAnimationFrame(() => historySearch.current?.focus());
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [historyOpen]);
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
      if (!sessionId) { startedSession.current = run.session_id; setSessionId(run.session_id); setComposingNew(false); }
      const next = { ...emptyTurn(run.run_id, String(run.status)), cursor: run.last_event_id ?? null }; setTurn(next); void listen(run);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "无法启动对话"); }
  };
  const history = historyOf(historyQuery.data);
  const timeline = useMemo(() => [...history, ...optimistic, ...turn.timeline].filter((item, index, all) => item.kind !== "message" || all.findIndex((candidate) => candidate.id === item.id) === index).slice(-100), [history, optimistic, turn.timeline]);
  useEffect(() => { window.requestAnimationFrame(() => transcriptEnd.current?.scrollIntoView({ block: "end" })); }, [sessionId, timeline.length, turn.progress]);
  const running = Boolean(turn.runId) && !terminal(turn.status);
  const stopping = turn.status === "cancelling";
  const placeholder = turn.approval ? "输入“同意一次”或“拒绝”…" : turn.clarification ? turn.clarification.question : speech.recording === "recording" ? "正在录音；松开后会转成文字…" : "问 OC，或交代一件事…";
  const selectedSession = sessions.find((session) => session.id === sessionId);
  const currentTitle = composingNew || !sessionId ? "新对话" : sessionTitle(selectedSession);
  const filteredSessions = useMemo(() => {
    const query = sessionSearch.trim().toLocaleLowerCase("zh-CN");
    if (!query) return sessions;
    return sessions.filter((session) => `${session.title ?? ""}\n${session.preview ?? ""}`.toLocaleLowerCase("zh-CN").includes(query));
  }, [sessionSearch, sessions]);
  const groupedSessions = useMemo(() => groupSessions(filteredSessions), [filteredSessions]);
  const resetConversation = () => {
    controller.current?.abort(); selectionInitialized.current = true;
    setSessionId(""); setComposingNew(true); setHistoryOpen(false); setSessionSearch("");
    setOptimistic([]); setTurn(emptyTurn()); setDraft(""); setError(""); setNetwork("idle");
    window.requestAnimationFrame(() => input.current?.focus());
  };
  const selectSession = (id: string) => {
    selectionInitialized.current = true; setComposingNew(false); setHistoryOpen(false); setSessionSearch(""); setSessionId(id);
  };
  return <section className="oc-mobile-next__chat" aria-label="与 Resident Hermes 对话">
    <header className="oc-mobile-next__chatbar">
      <button type="button" className="oc-mobile-next__chatbar-action" aria-label="打开最近聊天" aria-expanded={historyOpen} onClick={() => setHistoryOpen(true)}><HistoryGlyph /></button>
      <div><span>聊天</span><h1>{currentTitle}</h1><p>{stopping ? "正在停止" : network === "streaming" ? "OC 正在处理" : network === "interrupted" ? "连接需要恢复" : composingNew || !sessionId ? "开始一个新话题" : "继续这段对话"}</p></div>
      <button type="button" className="oc-mobile-next__chatbar-action" aria-label="新建对话" onClick={resetConversation}><NewChatGlyph /></button>
    </header>
    {historyOpen ? <div className="oc-mobile-next__history-layer" role="presentation" onPointerDown={(event) => { if (event.target === event.currentTarget) setHistoryOpen(false); }}>
      <aside className="oc-mobile-next__history-panel" role="dialog" aria-modal="true" aria-label="最近聊天">
        <header><div><span>CONVERSATIONS</span><h2>最近聊天</h2></div><button type="button" aria-label="关闭最近聊天" onClick={() => setHistoryOpen(false)}>×</button></header>
        <button type="button" className="oc-mobile-next__history-new" onClick={resetConversation}><NewChatGlyph /><span>新建对话</span></button>
        <label className="oc-mobile-next__history-search"><span aria-hidden="true">⌕</span><input ref={historySearch} type="search" value={sessionSearch} onChange={(event) => setSessionSearch(event.target.value)} placeholder="搜索对话" aria-label="搜索最近聊天" /></label>
        <div className="oc-mobile-next__history-scroll">
          {sessionsQuery.isPending ? <p className="oc-mobile-next__history-state">正在读取对话…</p> : null}
          {sessionsQuery.isError ? <div className="oc-mobile-next__history-state"><p>最近聊天暂时无法读取。</p><button type="button" onClick={() => void sessionsQuery.refetch()}>重新加载</button></div> : null}
          {!sessionsQuery.isPending && !sessionsQuery.isError && !groupedSessions.length ? <p className="oc-mobile-next__history-state">{sessionSearch ? "没有匹配的对话" : "还没有历史对话"}</p> : null}
          {groupedSessions.map((group) => <section key={group.label} className="oc-mobile-next__history-group"><h3>{group.label}</h3>{group.sessions.map((session) => <button key={session.id} type="button" aria-current={session.id === sessionId ? "true" : undefined} onClick={() => selectSession(session.id)}><span><strong>{sessionTitle(session)}</strong>{session.preview && session.preview !== session.title ? <small>{session.preview}</small> : null}</span><time>{sessionTimeLabel(session)}</time></button>)}</section>)}
        </div>
      </aside>
    </div> : null}
    {pending ? <div className="oc-mobile-next__context"><span>当前现场</span><strong>{pending.label}</strong><button type="button" onClick={clearPending} aria-label="解除当前现场">×</button></div> : null}
    <div className="oc-mobile-next__transcript" aria-live="polite">{sessionId && historyQuery.isPending ? <p>正在读取对话…</p> : null}{timeline.length ? timeline.map((item) => {
      if (item.kind !== "message") return null;
      const playback = speech.playback.id === item.id ? speech.playback.state : "idle";
      const playbackLabel = playback === "generating" ? "正在生成" : playback === "playing" ? "暂停" : playback === "paused" || playback === "ready" ? "继续" : "播报";
      return <article key={item.id} data-role={item.role}><small>{item.role === "assistant" ? "OC" : "你"}</small><p>{item.text}</p>{item.role === "assistant" ? <div className="oc-mobile-next__message-actions" aria-label="OC 回复操作"><button type="button" className="oc-mobile-next__message-action" disabled={!speech.configured || playback === "generating"} title={!speech.configured ? "语音服务暂不可用" : `${playbackLabel}这条 OC 回复`} aria-label={`${playbackLabel}这条 OC 回复`} aria-pressed={playback === "playing"} data-state={playback} onClick={() => void speech.speak(item.id, item.text)}><PlaybackGlyph state={playback} /><span>{playbackLabel}</span></button></div> : null}</article>;
    }) : <div className="oc-mobile-next__empty"><strong>{composingNew ? "开始一段新对话" : "有什么需要我替你处理？"}</strong><p>可以从一条消息、一个进行中的任务，或一句新的想法开始。</p></div>}{turn.progress ? <p className="oc-mobile-next__progress">{turn.progress}</p> : null}{turn.approval ? <p className="oc-mobile-next__interrupt"><strong>需要确认</strong>{turn.approval.summary}</p> : null}{turn.clarification ? <p className="oc-mobile-next__interrupt"><strong>需要补充</strong>{turn.clarification.question}</p> : null}{error ? <p className="oc-mobile-next__warning" role="alert">{error}</p> : null}<div ref={transcriptEnd} aria-hidden="true" /></div>
    <footer className="oc-mobile-next__composer"><textarea ref={input} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event: KeyboardEvent<HTMLTextAreaElement>) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void submit(); } }} rows={3} maxLength={4000} placeholder={placeholder} aria-label="发送给 Resident Hermes" />
      <div><button type="button" className="oc-mobile-next__voice" disabled={!speech.available && speech.recording === "idle"} onPointerDown={(event) => { if (speech.recording === "idle") { event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId); void speech.startRecording(); } }} onPointerUp={(event) => { if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId); if (speech.recording === "recording") speech.stopRecording(); }} onPointerCancel={() => { if (speech.recording === "recording") speech.stopRecording(); }} onClick={(event) => { if (event.detail !== 0) return; if (speech.recording === "recording") speech.stopRecording(); else if (speech.recording === "idle") void speech.startRecording(); }}>{speech.recording === "recording" ? "松开结束" : speech.recording === "transcribing" ? "正在转写" : "按住说话"}</button>{running ? <button type="button" disabled={stopping} onClick={() => { if (turn.runId) void assistantApi.stop(turn.runId).then(() => setTurn((state) => ({ ...state, status: "cancelling", progress: "停止请求已送达，正在等待运行结束。" }))).catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "停止没有送达")); }}>{stopping ? "正在停止" : "停止"}</button> : null}<button type="button" className="oc-mobile-next__send" disabled={!draft.trim() || speech.recording !== "idle"} onClick={() => void submit()}>{turn.approval ? "确认" : turn.clarification ? "回复" : running ? "补充" : "发送"}</button></div>
    </footer>
  </section>;
}
