import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { AssistantApprovalChoice, AssistantRun, AssistantSession } from "@oc/contract/assistant";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import { F8Conversation } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { assistantApi, notebookAssistantApi, streamAssistantEvents } from "@/query/assistant.api";
import { applyAssistantEvent, emptyTurn, terminal, toolStage, type AssistantTimelineItem, type ToolStage, type ToolTrace, type TurnState } from "./assistant-state";
import { assistantHref } from "./assistant-surface";
import { useSpeechControls, type PlaybackState } from "./speech-controls";

function object(value: unknown): Record<string, unknown> | null { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null; }
function content(value: unknown): string {
  if (typeof value === "string") return value;
  if (!Array.isArray(value)) return "";
  return value.map((part) => typeof part === "string" ? part : typeof object(part)?.text === "string" ? String(object(part)?.text) : "").filter(Boolean).join("\n");
}
function sessionsOf(value: Record<string, unknown> | undefined): AssistantSession[] {
  const direct = value?.sessions; const nested = object(direct);
  const rows = Array.isArray(direct) ? direct : Array.isArray(nested?.sessions) ? nested.sessions : Array.isArray(nested?.data) ? nested.data : [];
  return rows.map(object).filter((row): row is Record<string, unknown> => row !== null).map((row) => ({ ...row, id: String(row.id ?? row.session_id ?? ""), title: typeof row.title === "string" ? row.title : null, preview: typeof row.preview === "string" ? row.preview : null })).filter((row) => row.id);
}
function displayPayload(value: unknown): string | undefined {
  if (typeof value === "string") {
    try { return JSON.stringify(JSON.parse(value), null, 2); } catch { return value; }
  }
  try { return value == null ? undefined : JSON.stringify(value, null, 2); } catch { return String(value); }
}
function timelineOf(value: Record<string, unknown> | undefined): AssistantTimelineItem[] {
  if (!value) return [];
  const wrapped = object(value.session); const root = object(wrapped?.session) ?? wrapped ?? value;
  const rows = Array.isArray(root.messages) ? root.messages : Array.isArray(root.history) ? root.history : [];
  const result: AssistantTimelineItem[] = [];
  const pendingTools = new Map<string, number>();
  rows.map(object).filter((row): row is Record<string, unknown> => row !== null).forEach((row, rowIndex) => {
    const rowId = String(row.id ?? `history-${rowIndex}`);
    const role = String(row.role ?? "");
    if (role === "user") {
      const text = content(row.content ?? row.text ?? row.message);
      if (text) result.push({ kind: "message", id: `history-message:${rowId}`, role: "user", text });
      return;
    }
    if (role === "assistant") {
      const reasoning = content(row.reasoning_content ?? row.reasoning);
      if (reasoning) result.push({ kind: "reasoning", id: `history-reasoning:${rowId}`, text: reasoning });
      const text = content(row.content ?? row.text ?? row.message);
      if (text) result.push({ kind: "message", id: `history-message:${rowId}`, role: "assistant", text });
      const calls = Array.isArray(row.tool_calls) ? row.tool_calls : [];
      calls.map(object).filter((call): call is Record<string, unknown> => call !== null).forEach((call, callIndex) => {
        const fn = object(call.function) ?? {};
        const id = String(call.call_id ?? call.id ?? fn.id ?? `${rowId}-${callIndex}`);
        const name = String(fn.name ?? call.name ?? "tool");
        const args = displayPayload(fn.arguments ?? call.arguments ?? call.args);
        const tool: ToolTrace = { id, name, stage: toolStage(name), status: "running", ...(args === undefined ? {} : { args, argsChars: args.length }) };
        pendingTools.set(id, result.length);
        result.push({ kind: "tool", id: `history-tool:${id}`, tool });
      });
      return;
    }
    if (role === "tool") {
      const id = String(row.tool_call_id ?? "");
      const index = pendingTools.get(id);
      if (index === undefined) return;
      const previous = result[index];
      if (previous?.kind !== "tool") return;
      const output = content(row.content ?? row.text ?? row.message);
      result[index] = { ...previous, tool: { ...previous.tool, status: "done", ...(output ? { output, outputChars: output.length } : {}) } };
    }
  });
  return result;
}
function labelTime(value: unknown): string { if (!value) return ""; const date = new Date(typeof value === "number" ? value : String(value)); return Number.isNaN(date.valueOf()) ? "" : date.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" }); }
const choiceLabels: Record<AssistantApprovalChoice, string> = { once: "仅这次", session: "本会话", always: "始终允许", deny: "拒绝" };
const toolStageLabels: Record<ToolStage, string> = { discover: "发现 OC 能力入口", open: "打开 OC 上下文", invoke: "读取或执行 OC 能力", tool: "执行工具" };
const toolStatusLabels = { running: "进行中", done: "已完成", failed: "失败" } as const;

function targetLabel(target: string): string {
  if (target.startsWith("execution://")) {
    const [project, task] = target.slice("execution://".length).split("/");
    return `执行现场 · ${project || "未知项目"}${task ? ` · ${task}` : ""}`;
  }
  if (target.startsWith("message://")) return "业务消息上下文";
  return "关联业务上下文";
}

function ToolStep({ tool, index, summary }: { readonly tool: ToolTrace; readonly index: number; readonly summary?: string | undefined }) {
  return <section className="oc-m7-execution-trace" aria-label={summary ? undefined : "历史执行步骤"}>
    {summary ? <header><div><span>EXECUTION TRACE</span><h3>执行轨迹</h3></div><strong>{summary}</strong></header> : null}
    <details className="oc-m7-tool" data-stage={tool.stage} data-status={tool.status}>
      <summary><span><small>{String(index + 1).padStart(2, "0")}</small><strong>{toolStageLabels[tool.stage]}</strong></span><em>{toolStatusLabels[tool.status]}</em></summary>
      <div className="oc-m7-tool-body"><code>{tool.name} · {tool.id}</code>{tool.args !== undefined ? <section className="oc-m7-tool-payload"><header><strong>发送内容</strong><span>{tool.argsChars ?? tool.args.length} 字符{tool.argsTruncated ? " · 已截断" : ""}</span></header><pre>{tool.args}</pre></section> : null}{tool.output !== undefined ? <section className="oc-m7-tool-payload"><header><strong>返回内容</strong><span>{tool.outputChars ?? tool.output.length} 字符{tool.outputTruncated ? " · 已截断" : ""}</span></header><pre>{tool.output}</pre></section> : null}</div>
    </details>
  </section>;
}

function TimelineItem({ item, toolIndex, toolSummary, playback, speechEnabled, speechConfigured, speak }: { readonly item: AssistantTimelineItem; readonly toolIndex: number; readonly toolSummary?: string | undefined; readonly playback: { id: string; state: PlaybackState }; readonly speechEnabled: boolean; readonly speechConfigured: boolean; readonly speak: (id: string, text: string) => void }) {
  if (item.kind === "message") {
    const state = playback.id === item.id ? playback.state : "idle";
    const label = state === "generating" ? "生成 AI 语音" : state === "playing" ? "暂停" : state === "paused" || state === "ready" ? "继续播报" : "AI 播报";
    return <article className="oc-m7-message" data-role={item.role}><span>{item.role === "user" ? "YOU" : "HERMES"}</span><div><p>{item.text}</p>{item.role === "assistant" && speechEnabled ? <button type="button" className="oc-m7-speak" disabled={!speechConfigured || state === "generating"} title={!speechConfigured ? "服务端尚未配置语音能力" : undefined} aria-label={`${label}这条 Hermes 回复`} aria-pressed={state === "playing"} onClick={() => speak(item.id, item.text)}><i aria-hidden="true">{state === "playing" ? "Ⅱ" : "▶"}</i>{label}</button> : null}</div></article>;
  }
  if (item.kind === "reasoning") return <details className="oc-m7-reasoning"><summary><span>推理过程</span><small>{item.text.length} 字符</small></summary><pre>{item.text}</pre></details>;
  return <ToolStep tool={item.tool} index={toolIndex} summary={toolSummary} />;
}

function toolIndexAt(items: readonly AssistantTimelineItem[], index: number): number {
  let count = 0;
  for (let cursor = 0; cursor < index; cursor += 1) if (items[cursor]?.kind === "tool") count += 1;
  return count;
}

export function ChatSurface({ route, onNavigate, variant = "resident", tertiaryNavigation }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; readonly variant?: "resident" | "notebook"; readonly tertiaryNavigation?: ReactNode }) {
  const notebook = variant === "notebook";
  const api = notebook ? notebookAssistantApi : assistantApi;
  const sessionParam = notebook ? "notebook_session" : "assistant_session";
  const actionTarget = route.params.assistant_target;
  const chatHref = (session?: string) => notebook
    ? `/cockpit?${new URLSearchParams({ v: "notebook", notebook: "agent", ...(session ? { notebook_session: session } : {}), ...(actionTarget ? { assistant_target: actionTarget } : {}) }).toString()}`
    : assistantHref("chat", session ? { key: "assistant_session", value: session } : undefined, actionTarget);
  const client = useQueryClient();
  const sessionsQuery = useQuery({ queryKey: [variant, "sessions"] as const, queryFn: ({ signal }) => api.sessions(signal), staleTime: 10_000 });
  const sessionId = route.params[sessionParam] ?? "";
  const historyQuery = useQuery({ queryKey: [variant, "session", sessionId] as const, queryFn: ({ signal }) => api.session(sessionId, signal), staleTime: 5_000, enabled: Boolean(sessionId) });
  const sessions = sessionsOf(sessionsQuery.data);
  const history = timelineOf(historyQuery.data);
  const [optimistic, setOptimistic] = useState<AssistantTimelineItem[]>([]);
  const [turn, setTurn] = useState<TurnState>(() => emptyTurn());
  const [turnHistoryIds, setTurnHistoryIds] = useState<readonly string[] | null>(null);
  const [draft, setDraft] = useState("");
  const [historyLimit, setHistoryLimit] = useState(200);
  const [network, setNetwork] = useState<"idle" | "streaming" | "reconnecting" | "offline" | "interrupted">("idle");
  const [error, setError] = useState("");
  const [clarification, setClarification] = useState("");
  const [messageMode, setMessageMode] = useState<"queue" | "steer">("queue");
  const [lastSent, setLastSent] = useState("");
  const [newSessionOpen, setNewSessionOpen] = useState(false);
  const [speechError, setSpeechError] = useState("");
  const acceptTranscript = useCallback((text: string) => {
    setDraft((current) => current.trim() ? `${current.trimEnd()}\n${text}` : text);
    window.requestAnimationFrame(() => composer.current?.focus());
  }, []);
  const speech = useSpeechControls(acceptTranscript, setSpeechError, !notebook);
  const controller = useRef<AbortController | null>(null);
  const composer = useRef<HTMLTextAreaElement | null>(null);
  const startedSession = useRef("");
  const turnRef = useRef(turn);
  useEffect(() => { turnRef.current = turn; }, [turn]);
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => { if (newSessionOpen) composer.current?.focus(); }, [newSessionOpen]);
  useEffect(() => {
    if (startedSession.current === sessionId) {
      startedSession.current = "";
      setHistoryLimit(200);
      return;
    }
    controller.current?.abort();
    setOptimistic([]); setTurn(emptyTurn()); setTurnHistoryIds(null); setHistoryLimit(200); setError("");
  }, [sessionId]);

  const reloadSession = useCallback(async (id: string) => {
    await Promise.all([client.invalidateQueries({ queryKey: [variant, "sessions"] }), client.invalidateQueries({ queryKey: [variant, "session", id] })]);
  }, [client, variant]);

  const listen = useCallback(async (run: AssistantRun, initialCursor: string | null = null) => {
    controller.current?.abort(); const current = new AbortController(); controller.current = current;
    let cursor = initialCursor ?? run.last_event_id ?? null;
    setNetwork(navigator.onLine ? "streaming" : "offline"); setError("");
    try {
      for (let attempt = 0; attempt < 3 && !current.signal.aborted; attempt += 1) {
        if (!navigator.onLine) { setNetwork("offline"); throw new Error("网络离线；运行状态保持未知，恢复网络后可重连。"); }
        if (attempt) { setNetwork("reconnecting"); await new Promise((resolve) => window.setTimeout(resolve, 450)); }
        try {
          await streamAssistantEvents(run.run_id, cursor, current.signal, (event) => {
            cursor = typeof event.event_id === "string" ? event.event_id : typeof event.id === "string" ? event.id : cursor;
            setTurn((state) => applyAssistantEvent(state, event));
          }, notebook ? "notebook-assistant" : "assistant");
        } catch (caught) { if (attempt === 2) throw caught; continue; }
        if (current.signal.aborted) return;
        const status = await api.run(run.run_id, current.signal);
        setTurn((state) => ({ ...state, status: status.status, cursor: status.last_event_id ?? state.cursor }));
        if (terminal(String(status.status))) {
          setNetwork("idle");
          await reloadSession(run.session_id);
          return;
        }
      }
      if (!current.signal.aborted) throw new Error("事件流中断；当前运行没有被标记为完成。请重连继续读取。");
    } catch (caught) {
      if (!current.signal.aborted) { setNetwork("interrupted"); setError(caught instanceof Error ? caught.message : "事件流中断"); }
    }
  }, [api, notebook, reloadSession]);

  const send = async () => {
    const message = draft.trim(); if (!message) return;
    const replacesSettledTurn = Boolean(turn.runId) && terminal(turn.status);
    setDraft(""); setLastSent(message); setError(""); setOptimistic((items) => replacesSettledTurn ? [{ kind: "message", id: `optimistic:${Date.now()}`, role: "user", text: message }] : [...items, { kind: "message", id: `optimistic:${Date.now()}`, role: "user", text: message }]);
    if (turn.runId && !terminal(turn.status)) {
      try { await api.message(turn.runId, message, messageMode, actionTarget); } catch (caught) { setError(caught instanceof Error ? caught.message : "补充消息没有送达运行"); }
      return;
    }
    setTurnHistoryIds(history.map((item) => item.id));
    try {
      const run = await api.start(message, sessionId || undefined, actionTarget);
      if (!sessionId) {
        startedSession.current = run.session_id;
        setNewSessionOpen(false);
        onNavigate(chatHref(run.session_id));
      }
      const started = { ...emptyTurn(run.run_id, String(run.status)), cursor: run.last_event_id ?? null };
      setTurn(started); void listen(run, started.cursor);
    } catch (caught) { setTurnHistoryIds(null); setNetwork("idle"); setError(caught instanceof Error ? caught.message : "无法启动助理运行"); }
  };
  const onComposerKey = (event: KeyboardEvent<HTMLTextAreaElement>) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(); } };
  const visible = useMemo(() => {
    const committedIds = turnHistoryIds === null ? null : new Set(turnHistoryIds);
    const committed = committedIds === null ? history : history.filter((item) => committedIds.has(item.id));
    const combined = [...committed, ...optimistic];
    return combined.slice(-historyLimit);
  }, [history, optimistic, turnHistoryIds, historyLimit]);
  const hidden = Math.max(0, history.length + optimistic.length - historyLimit);
  const running = Boolean(turn.runId) && !terminal(turn.status);
  const selectedKnown = !sessionId || sessions.some((session) => session.id === sessionId) || historyQuery.isSuccess || Boolean(turn.runId);
  const historyPending = Boolean(sessionId) && historyQuery.isPending && !turn.runId;
  const firstLiveTool = turn.timeline.find((item) => item.kind === "tool")?.id;
  const emptyConversation = !historyPending
    && visible.length === 0
    && turn.timeline.length === 0
    && !turn.progress
    && !turn.approval
    && !turn.clarification;
  const beginNewSession = () => {
    controller.current?.abort();
    setOptimistic([]); setTurn(emptyTurn()); setTurnHistoryIds(null); setDraft(""); setHistoryLimit(200); setNetwork("idle"); setError("");
    setNewSessionOpen(true);
    onNavigate(chatHref());
    window.requestAnimationFrame(() => composer.current?.focus());
  };
  const answerApproval = async (choice: AssistantApprovalChoice) => { if (!turn.runId || !turn.approval) return; try { await api.approve(turn.runId, turn.approval.id, choice); setTurn((state) => ({ ...state, status: "running", approval: null })); } catch (caught) { setError(caught instanceof Error ? caught.message : "批准没有送达"); } };
  const answerClarification = async (response: string) => { if (!turn.runId || !turn.clarification || !response.trim()) return; try { await api.clarify(turn.runId, turn.clarification.id, response.trim()); setTurn((state) => ({ ...state, status: "running", clarification: null })); setClarification(""); } catch (caught) { setError(caught instanceof Error ? caught.message : "澄清没有送达"); } };
  const reconnect = useCallback(async () => { const runId = turnRef.current.runId; if (!runId) return; try { const run = await api.run(runId); if (terminal(String(run.status))) { setTurn((state) => ({ ...state, status: run.status })); setNetwork("idle"); if (sessionId) await reloadSession(sessionId); } else void listen(run, turnRef.current.cursor); } catch (caught) { setError(caught instanceof Error ? caught.message : "重连失败"); } }, [api, listen, reloadSession, sessionId]);
  useEffect(() => {
    const resume = () => { if (document.visibilityState === "visible" && ["interrupted", "offline"].includes(network)) void reconnect(); };
    document.addEventListener("visibilitychange", resume); window.addEventListener("online", resume);
    return () => { document.removeEventListener("visibilitychange", resume); window.removeEventListener("online", resume); };
  }, [network, reconnect]);
  const contextBanner = actionTarget ? <aside className="oc-m7-chat-context" aria-label="当前对话上下文"><span>已关联</span><strong>{targetLabel(actionTarget)}</strong><code>{actionTarget}</code><small>首轮消息会把这个 typed ref 交给 Resident；浏览器不在本地执行现场动作。</small></aside> : null;
  const renderComposer = (placement: "empty" | "docked") => <footer className={`oc-m7-composer oc-m7-composer--${placement}`} data-recording={speech.recording === "recording" || undefined}><textarea ref={composer} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={onComposerKey} rows={placement === "empty" ? 3 : 2} maxLength={4000} aria-label={`给 ${notebook ? "Notebook" : "Resident"} Hermes 发消息`} placeholder={speech.recording === "recording" ? "正在录音；停止后文字会出现在这里…" : speech.recording === "transcribing" ? "正在转成文字…" : running ? messageMode === "queue" ? "补充消息会排到当前轮之后…" : "补充消息会插入当前运行…" : notebook ? "搜索、整理、建链或修改你的 Obsidian 笔记…" : "问 OC，或交代一件事…"} /><div className="oc-m7-composer-controls"><span>{draft.length}/4000 · Enter 发送 · Shift+Enter 换行</span><label className="oc-m7-speech-language">语言<select value={speech.language} disabled={speech.recording !== "idle"} onChange={(event) => speech.setLanguage(event.target.value as "auto" | "zh" | "en")} aria-label="语音识别与播报语言"><option value="auto">自动</option><option value="zh">中文</option><option value="en">English</option></select></label>{speech.recording === "recording" ? <><strong className="oc-m7-recording-time" role="status"><i />录音 {Math.floor(speech.recordingSeconds / 60)}:{String(speech.recordingSeconds % 60).padStart(2, "0")}</strong><button type="button" onClick={speech.cancelRecording}>取消</button><button type="button" className="oc-m7-microphone" onClick={speech.stopRecording}>停止录音</button></> : <button type="button" className="oc-m7-microphone" disabled={!speech.available || speech.recording !== "idle"} title={!speech.supported ? "当前浏览器不支持录音" : speech.capabilityPending ? "正在检查语音服务" : !speech.available ? "服务端尚未配置语音能力" : undefined} onClick={() => void speech.startRecording()}>{speech.recording === "requesting" ? "正在打开麦克风" : speech.recording === "transcribing" ? "正在转写" : "● 语音"}</button>}{running ? <label>补充方式<select value={messageMode} onChange={(event) => setMessageMode(event.target.value as "queue" | "steer")}><option value="queue">排到下一步</option><option value="steer">插入当前运行</option></select></label> : null}{running ? <button type="button" onClick={() => { const runId = turn.runId; if (runId) void api.stop(runId).then(() => setTurn((state) => ({ ...state, status: "cancelling" }))).catch((caught: unknown) => setError(caught instanceof Error ? caught.message : "停止请求没有送达")); }}>停止</button> : null}<button type="button" disabled={!draft.trim() || speech.recording !== "idle"} onClick={() => void send()}>{running ? messageMode === "queue" ? "排队" : "插入" : "发送"}</button></div></footer>;
  return <F8Conversation label={notebook ? "笔记管理" : "聊天"} state={sessionsQuery.isError ? "partial" : "normal"} route={{ canonicalHref: chatHref(), detailParam: sessionParam, selectionActive: Boolean(sessionId || newSessionOpen), restorationKey: "assistant-title" }}
    identity={<IdentityBand eyebrow={notebook ? "Knowledge · Notebook Agent" : "Assistant · Resident"} title={notebook ? "Notebook Hermes" : "Resident Hermes"} meta={<span>{sessions.length} 个可见会话 · {network === "streaming" ? "事件流连接中" : network === "idle" ? "待命" : "连接需处理"}</span>} />}
    tertiaryNavigation={tertiaryNavigation}
    secondary={<section className="oc-m7-session-index"><header><span>SESSION TRAIL</span><h2>会话</h2><button type="button" onClick={beginNewSession}>＋ 新会话</button></header>
        {sessionsQuery.isPending ? <p>正在读取会话…</p> : sessionsQuery.isError ? <p role="alert">会话索引暂不可达。</p> : !sessions.length ? <p>还没有 {notebook ? "Notebook" : "Resident"} 会话。</p> : sessions.map((session) => <button type="button" key={session.id} aria-current={session.id === sessionId || undefined} onClick={() => { setNewSessionOpen(false); onNavigate(chatHref(session.id)); }}><strong>{session.title || "Hermes 会话"}</strong><span>{session.preview || "没有预览"}</span><small>{session.id} {labelTime(session.updated_at)}</small></button>)}
      </section>}
    primary={<section className="oc-m7-conversation" data-notebook={notebook || undefined} id="assistant-title" tabIndex={-1} aria-label={newSessionOpen ? "新会话窗口" : "Resident Hermes 对话"}>
        {!sessionId && newSessionOpen ? <button type="button" className="oc-m7-conversation-back" onClick={() => { setNewSessionOpen(false); onNavigate(chatHref()); }}>← 会话列表</button> : null}
        {sessionId ? <header><button type="button" onClick={() => { setNewSessionOpen(false); onNavigate(chatHref()); }}>← 会话列表</button><div><span>ACTIVE SESSION</span><strong>{sessionId}</strong></div><em data-state={network}>{running ? turn.status : "已连接"}</em></header> : null}
        <div className="oc-m7-transcript" aria-live="polite" aria-busy={historyPending || undefined} data-empty={emptyConversation || undefined}>
          {hidden ? <button type="button" onClick={() => setHistoryLimit((value) => value + 200)}>显示更早的 {Math.min(200, hidden)} 条</button> : null}
          {historyPending ? <p>正在读取 Hermes 历史…</p> : historyQuery.isError && !turn.runId ? <p role="alert">历史读取失败；会话深链仍保留。</p> : null}
          {!selectedKnown ? <p role="alert">这条会话不存在，或当前身份不可见。</p> : null}
          {emptyConversation ? <div className="oc-m7-chat-empty">{contextBanner}<h2>{notebook ? "想从笔记里找什么，或改什么？" : "有什么需要我替你处理？"}</h2>{notebook ? <p className="oc-m7-notebook-scope">仅经 OC MCP · notebook ↔ team/notebook-editor · 15 分钟 Git 同步</p> : null}{renderComposer("empty")}</div> : <>{contextBanner}{visible.map((item, index) => <TimelineItem key={item.id} item={item} toolIndex={toolIndexAt(visible, index)} playback={speech.playback} speechEnabled={!notebook} speechConfigured={speech.configured} speak={(id, text) => void speech.speak(id, text)} />)}</>}
          {turn.timeline.length ? <section className="oc-m7-turn-timeline" aria-label={turn.tools.length ? "执行轨迹" : "本轮回复"}>{turn.timeline.map((item, index) => <TimelineItem key={item.id} item={item} toolIndex={toolIndexAt(turn.timeline, index)} toolSummary={item.id === firstLiveTool ? `${turn.tools.length} 步${turn.usage === null ? "" : ` · ${turn.usage} tokens`}` : undefined} playback={speech.playback} speechEnabled={!notebook} speechConfigured={speech.configured} speak={(id, text) => void speech.speak(id, text)} />)}</section> : null}
          {turn.progress ? <p className="oc-m7-progress">RUNNING · {turn.progress}</p> : null}
          {speechError ? <p className="oc-m7-speech-error" role="alert">{speechError}</p> : null}
          {turn.approval ? <section className="oc-m7-interrupt" aria-label="待批准"><span>APPROVAL REQUIRED</span><strong>{turn.approval.summary}</strong><div>{turn.approval.choices.map((choice) => <button type="button" key={choice} onClick={() => void answerApproval(choice)}>{choiceLabels[choice]}</button>)}</div></section> : null}
          {turn.clarification ? <section className="oc-m7-interrupt" aria-label="待澄清"><span>CLARIFICATION</span><strong>{turn.clarification.question}</strong>{turn.clarification.choices.length ? <div>{turn.clarification.choices.map((choice) => <button type="button" key={choice} onClick={() => void answerClarification(choice)}>{choice}</button>)}</div> : <form onSubmit={(event) => { event.preventDefault(); void answerClarification(clarification); }}><input value={clarification} onChange={(event) => setClarification(event.target.value)} aria-label="补充信息" /><button type="submit">送出</button></form>}</section> : null}
          {error || turn.error ? <div className="oc-m7-stream-error" role="alert"><strong>运行状态没有被伪装为完成</strong><p>{error || turn.error}</p><div>{turn.runId ? <button type="button" onClick={() => void reconnect()}>重连事件流</button> : null}{lastSent ? <button type="button" onClick={() => setDraft(lastSent)}>恢复上一条到输入框</button> : null}</div></div> : null}
        </div>
        {!emptyConversation ? renderComposer("docked") : null}
      </section>}
    evidence={<EvidenceFooter items={[{ label: "Transport", value: "SSE · cursor reconnect ×3" }, { label: "History", value: "200-message progressive window" }, { label: "State", value: network === "interrupted" ? "interrupted, not complete" : turn.status }]} />} />;
}
