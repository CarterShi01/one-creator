import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { mockRequest, rowsOf, streamNativeEvents } from "./transport";

/** Native data stays on this dedicated origin; no OC Panel/business API imports. */
function Mock() {
  const [sessions, setSessions] = useState<Record<string, unknown>[]>([]);
  const [session, setSession] = useState("");
  const [history, setHistory] = useState<unknown>(null);
  const [message, setMessage] = useState("");
  const [run, setRun] = useState<Record<string, unknown> | null>(null);
  const [events, setEvents] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const refresh = async () => setSessions(rowsOf(await mockRequest("sessions")));
  const attempt = async (action: () => Promise<void>) => {
    setError(""); try { await action(); } catch (caught) { setError(String(caught)); }
  };
  useEffect(() => { void attempt(refresh); return () => controller.current?.abort(); }, []);
  const select = async (id: string) => {
    controller.current?.abort(); setSession(id); setRun(null); setEvents([]); setHistory(null);
    if (id) setHistory(await mockRequest(`sessions/${encodeURIComponent(id)}`));
  };
  const inspect = async () => {
    if (run?.run_id) setRun(await mockRequest(`runs/${encodeURIComponent(String(run.run_id))}`));
  };
  const send = async () => {
    setBusy(true);
    try {
      const started = await mockRequest("turns", { message, ...(session ? { session_id: session } : {}) });
      setRun(started); setSession(String(started.session_id)); setMessage(""); setEvents([]);
      controller.current?.abort(); const current = new AbortController(); controller.current = current;
      // Native SSE is deliberately not reinterpreted as the old Panel event schema.
      await streamNativeEvents(String(started.run_id), current.signal, (frame) => setEvents((rows) => [...rows.slice(-199), frame]));
      if (!current.signal.aborted) {
        setRun(await mockRequest(`runs/${encodeURIComponent(String(started.run_id))}`));
        setHistory(await mockRequest(`sessions/${encodeURIComponent(String(started.session_id))}`));
        await refresh();
      }
    } finally { setBusy(false); }
  };
  const control = async (action: string, body: Record<string, unknown>) => {
    if (run?.run_id) await mockRequest(`runs/${encodeURIComponent(String(run.run_id))}/${action}`, body);
  };
  return <main><header><h1>Hermes external mock</h1><p>独立私有 Conversation；不是 OC Productsite、Console 或 Workspace。业务能力仅经普通 MCP。</p></header>
    {error ? <p role="alert">{error} · 未将未知运行标记为完成。</p> : null}
    <nav><button disabled={busy} onClick={() => void attempt(() => select(""))}>新会话</button><button onClick={() => void attempt(refresh)}>刷新会话</button>{sessions.map((row) => {
      const id = String(row.id ?? row.session_id ?? "");
      return <button key={id} disabled={busy} onClick={() => void attempt(() => select(id))}>{String(row.title ?? id)}</button>;
    })}</nav><h2>{session || "新会话"}</h2><pre>{history ? JSON.stringify(history, null, 2) : "尚未读取原生历史"}</pre>
    <form onSubmit={(event) => { event.preventDefault(); void attempt(send); }}><textarea aria-label="消息" maxLength={4000} value={message} onChange={(event) => setMessage(event.target.value)} /><button disabled={busy || !message.trim()}>发送新轮</button></form>
    {run ? <section><h2>原生运行 · {String(run.status)}</h2><button onClick={() => void attempt(inspect)}>查询状态</button><button onClick={() => void attempt(() => control("stop", {}))}>停止运行</button>
      <button disabled={!message.trim()} onClick={() => void attempt(() => control("messages", { message }))}>Steer（不冒充 queue）</button>
      {run.pending_approval_id ? ["once", "session", "always", "deny"].map((choice) => <button key={choice} onClick={() => void attempt(() => control("approval", { approval_id: run.pending_approval_id, choice }))}>{choice}</button>) : null}
      <p>事件流不支持已验证的 cursor 重放；断开后请查询状态，不自动重发消息。</p><pre aria-live="polite">{events.join("\n\n")}</pre></section> : null}
  </main>;
}
createRoot(document.getElementById("root")!).render(<Mock />);