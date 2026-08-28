import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CircleSlash2,
  Clipboard,
  Clock3,
  LoaderCircle,
  RotateCcw,
  Send,
  Square,
  Terminal,
  Wrench,
} from "lucide-react";
import type { AgentApprovalChoice, AgentMessageMode } from "../../../contract/agent";
import type { SessionTurn } from "../../../contract/session";
import {
  appendSessionTurn,
  createSession,
  fetchSession,
} from "../api";
import { isTerminal, useAgentRun, type ToolCard } from "../agent/useAgentRun";
import { MarkdownText } from "./MarkdownText";

const RELAY_HINT: Record<string, string> = {
  "gateway-not-configured": "后台运行时未接入 —— OC_HERMES_GATEWAY_URL 没配。",
  "gateway-unauthorized": "后台拒绝鉴权 —— API_SERVER_KEY 多半为空。",
  "gateway-unreachable": "够不到后台运行时（8643 只在内网可达）。",
  "brain-unreachable": "够不到私域大脑 —— 隧道断了。",
};

const APPROVAL_LABEL: Record<string, string> = {
  once: "允许这次",
  session: "本次会话允许",
  always: "始终允许",
  deny: "拒绝",
};

function ToolRow({ card }: { card: ToolCard }) {
  const Icon = card.name === "terminal" ? Terminal : Wrench;
  return (
    <details className="oc-agent-tool" data-status={card.status}>
      <summary>
        <Icon size={12} aria-hidden />
        <span className="mono">{card.name}</span>
        {card.status === "running" && <LoaderCircle size={11} className="animate-spin" aria-hidden />}
        {card.status === "done" && <CheckCircle2 size={11} aria-hidden />}
        {card.status === "failed" && <AlertTriangle size={11} aria-hidden />}
      </summary>
      {card.args && <pre className="oc-agent-pre mono">{card.args}</pre>}
      {card.output && <pre className="oc-agent-pre mono">{card.output}</pre>}
    </details>
  );
}

function usageLabel(usage: {
  inputTokens: number | null;
  outputTokens: number | null;
  totalTokens: number | null;
  cost: number | null;
}): string {
  const tokens = usage.totalTokens ?? (
    usage.inputTokens != null && usage.outputTokens != null
      ? usage.inputTokens + usage.outputTokens
      : null
  );
  const parts = [tokens == null ? null : `${tokens} tokens`];
  if (usage.cost != null) parts.push(`$${usage.cost.toFixed(4)}`);
  return parts.filter(Boolean).join(" · ") || "usage 已更新";
}

function draftStorageKey(sessionId: string | null): string {
  return `oc-agent-draft:${sessionId ?? "new"}`;
}

function actionTargetRef(selection?: string): string | undefined {
  const target = selection?.trim();
  return target && /^(?:project|goal|workitem):\/\/[^\s?#]+$/.test(target)
    ? target
    : undefined;
}

/** Action Tab 的常驻 Hermes 对话面；run 交互语义与 WebUI 同构，业务写仍由工具 approval 把关。 */
export function AgentChat({
  flow,
  context,
  sessionId = null,
  onSessionChange,
  onSessionUpdated,
}: {
  flow?: { id: string; label: string; prompt?: string; skill?: string };
  context?: { view?: string; selection?: string };
  sessionId?: string | null;
  onSessionChange?: (id: string | null) => void;
  onSessionUpdated?: () => void;
} = {}) {
  const {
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
  } = useAgentRun();
  const [draft, setDraft] = useState("");
  const [clarifyDraft, setClarifyDraft] = useState("");
  const [turns, setTurns] = useState<readonly SessionTurn[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const selfOpenedSession = useRef<string | null>(null);
  const clarifyInput = useRef<HTMLTextAreaElement>(null);
  const notifiedRun = useRef<string | null>(null);

  const blocked = state.approval != null || state.clarify != null;
  const canSend = !busy && !blocked && draft.trim().length > 0;
  const canControl = busy && !blocked && draft.trim().length > 0;

  useEffect(() => {
    try {
      setDraft(window.localStorage.getItem(draftStorageKey(sessionId)) ?? "");
    } catch {
      setDraft("");
    }
  }, [sessionId]);

  useEffect(() => {
    try {
      window.localStorage.setItem(draftStorageKey(sessionId), draft);
    } catch {
      // Storage 被禁用不影响发送；只退化为当前组件生命周期内保存。
    }
  }, [draft, sessionId]);

  useEffect(() => {
    let alive = true;
    if (!sessionId) {
      setTurns([]);
      setHistoryError(null);
      reset();
      return () => { alive = false; };
    }
    if (selfOpenedSession.current === sessionId) {
      selfOpenedSession.current = null;
      return () => { alive = false; };
    }
    fetchSession(sessionId)
      .then(async ({ session }) => {
        if (!alive) return;
        setTurns(session.turns);
        setHistoryError(null);
        const last = session.turns.at(-1);
        if (last) await resume(last.run_id);
        else reset();
      })
      .catch((error) => {
        if (!alive) return;
        setTurns([]);
        setHistoryError(error instanceof Error ? error.message : String(error));
        reset();
      });
    return () => { alive = false; };
  }, [reset, resume, sessionId]);

  useEffect(() => {
    if (!state.runId || !isTerminal(state.status) || notifiedRun.current === state.runId) return;
    notifiedRun.current = state.runId;
    if (document.hidden && "Notification" in window && Notification.permission === "granted") {
      new Notification(state.title || "Cockpit 后台任务已结束", {
        body: state.status === "completed" ? "Hermes 已完成本轮处理。" : `运行状态：${state.status}`,
      });
    }
  }, [state.runId, state.status, state.title]);

  const compose = (text: string): string => {
    if (!flow?.prompt) return text;
    const where = context?.view
      ? `\n\n（当前在「${context.view}」页${context.selection ? `，选中 ${context.selection}` : ""}）`
      : "";
    return `${flow.prompt}${where}${text ? `\n\n创始人补充：${text}` : ""}`;
  };

  const recordTurn = async (sid: string, question: string, runId: string): Promise<void> => {
    const response = await appendSessionTurn(sid, {
      question,
      run_id: runId,
      ...(flow?.id ? { flow_id: flow.id } : {}),
    });
    setTurns(response.session.turns);
    onSessionUpdated?.();
  };

  const begin = async (raw: string): Promise<boolean> => {
    const userText = raw.trim();
    if (!userText && !flow?.prompt) return false;
    let sid = sessionId;
    if (!sid) {
      const created = await createSession();
      sid = created.session.id;
      selfOpenedSession.current = sid;
      setTurns(created.session.turns);
      onSessionChange?.(sid);
    }
    const question = compose(userText);
    const run = await start({
      message: question,
      session_id: sid,
      ...(actionTargetRef(context?.selection)
        ? { action_target_ref: actionTargetRef(context?.selection) }
        : {}),
    });
    if (!run?.run_id) return false;
    try {
      await recordTurn(sid, question, run.run_id);
    } catch (error) {
      setHistoryError(`运行已开始，但会话索引写入失败：${error instanceof Error ? error.message : String(error)}`);
    }
    return true;
  };

  const requestBegin = async (raw: string): Promise<boolean> => {
    try {
      setHistoryError(null);
      return await begin(raw);
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : String(error));
      return false;
    }
  };

  const sendNew = async (): Promise<void> => {
    const text = draft.trim();
    if (!canSend) return;
    if (await requestBegin(text)) setDraft("");
  };

  const sendControl = async (mode: AgentMessageMode): Promise<void> => {
    const text = draft.trim();
    if (!canControl) return;
    if (await say(text, mode)) setDraft("");
  };

  const answerClarify = async (answer: string): Promise<void> => {
    const value = answer.trim();
    if (!value || controlBusy) return;
    if (await clarify(value)) setClarifyDraft("");
  };

  const statusLabel = useMemo(() => {
    if (connection === "reconnecting") return "连接中断，正在续传…";
    if (connection === "connecting") return "正在连接事件流…";
    if (busy) return state.progress || "Hermes 正在处理…";
    return null;
  }, [busy, connection, state.progress]);

  return (
    <section className="oc-agent" aria-label="后台 agent 对话"
      data-run-id={state.runId ?? undefined} data-run-status={state.status}
      data-connection={connection}>
      <div className="oc-agent-body" aria-live="polite">
        {turns.length > 0 && (
          <details className="oc-agent-history">
            <summary>本会话历史 · {turns.length} 轮</summary>
            <div className="grid gap-2 pt-2">
              {turns.map((turn) => (
                <article key={`${turn.run_id}:${turn.at}`} className="oc-agent-history-row">
                  <p>{turn.question}</p>
                  <span className="mono">{turn.run_id}</span>
                  <button type="button" className="oc-btn" disabled={busy}
                    onClick={() => void resume(turn.run_id)}>查看这一轮</button>
                  <button type="button" className="oc-btn" disabled={busy}
                    onClick={() => void requestBegin(turn.question)}>
                    <RotateCcw size={11} aria-hidden />重试
                  </button>
                </article>
              ))}
            </div>
          </details>
        )}

        {historyError && <p className="oc-agent-relayerr" role="alert">{historyError}</p>}
        {state.relayError && (
          <p className="oc-agent-relayerr" role="alert">
            {RELAY_HINT[state.relayError.code] ?? state.relayError.message}
            <span className="mono"> ({state.relayError.code})</span>
          </p>
        )}
        {controlError && <p className="oc-agent-relayerr" role="alert">控制请求失败：{controlError}</p>}

        {state.title && <h3 className="oc-agent-title">{state.title}</h3>}
        {state.reasoning && (
          <details className="oc-agent-think">
            <summary>思考</summary>
            <pre className="oc-agent-pre">{state.reasoning}</pre>
          </details>
        )}
        {state.tools.map((card) => <ToolRow key={card.id} card={card} />)}
        {statusLabel && <p className="oc-agent-progress">{statusLabel}</p>}

        {state.text && (
          <article className="oc-agent-text">
            <MarkdownText text={state.text} />
            <button type="button" className="oc-icon-btn oc-agent-copy" aria-label="复制回答"
              onClick={() => {
                void navigator.clipboard.writeText(state.text).then(() => {
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 1200);
                });
              }}>
              <Clipboard size={12} aria-hidden />{copied ? "已复制" : "复制"}
            </button>
          </article>
        )}

        {state.usage && (
          <p className="oc-agent-usage"><Clock3 size={11} aria-hidden />{usageLabel(state.usage)}</p>
        )}
        {state.error && <p className="oc-agent-relayerr" role="alert">{state.error}</p>}
        {state.unknownEvents > 0 && (
          <p className="oc-agent-unknown">
            收到 {state.unknownEvents} 条本座舱还不认识的事件 —— 后台版本比这里新。
          </p>
        )}

        {state.approval && (
          <div className="oc-agent-ask" role="region" aria-label="待批准">
            <strong>{state.approval.summary}</strong>
            {state.approval.description && state.approval.description !== state.approval.summary && (
              <p className="m-0">{state.approval.description}</p>
            )}
            {state.approval.command && <pre className="oc-agent-pre mono">{state.approval.command}</pre>}
            {state.approval.patternKeys.length > 0 && (
              <p className="oc-agent-note">范围：{state.approval.patternKeys.join("、")}</p>
            )}
            {state.approval.risk && <p className="oc-agent-note">风险：{state.approval.risk}</p>}
            <div className="flex flex-wrap gap-2">
              {state.approval.choices.map((choice) => (
                <button key={choice} type="button" className="oc-btn"
                  disabled={controlBusy != null}
                  onClick={() => void approve(choice as AgentApprovalChoice)}>
                  {controlBusy === "approval" && <LoaderCircle size={11} className="animate-spin" aria-hidden />}
                  {APPROVAL_LABEL[choice] ?? choice}
                </button>
              ))}
            </div>
          </div>
        )}

        {state.clarify && (
          <div className="oc-agent-ask" role="region" aria-label="待澄清">
            <strong>{state.clarify.question}</strong>
            {state.clarify.inputMode && (
              <p className="oc-agent-note">回答方式：{state.clarify.inputMode}</p>
            )}
            {state.clarify.choices.length > 0 && (
              <div className="oc-agent-choices" role="group" aria-label="可选回答">
                {state.clarify.choices.map((choice, index) => (
                  <button key={choice} type="button" className="oc-agent-choice"
                    disabled={controlBusy != null}
                    onClick={() => void answerClarify(choice)}>
                    <span>{index + 1}</span>{choice}
                  </button>
                ))}
                <button type="button" className="oc-agent-choice" disabled={controlBusy != null}
                  onClick={() => clarifyInput.current?.focus()}>
                  <span>•</span>其他
                </button>
              </div>
            )}
            <textarea ref={clarifyInput} rows={2} value={clarifyDraft} maxLength={4000}
              placeholder={state.clarify.choices.length ? "也可以输入其他答案…" : "输入回答…"}
              disabled={controlBusy != null}
              onChange={(event) => setClarifyDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void answerClarify(clarifyDraft);
                }
              }} />
            <button type="button" className="oc-btn action-primary"
              disabled={!clarifyDraft.trim() || controlBusy != null}
              onClick={() => void answerClarify(clarifyDraft)}>
              {controlBusy === "clarify" && <LoaderCircle size={11} className="animate-spin" aria-hidden />}
              回答
            </button>
          </div>
        )}
      </div>

      <footer className="oc-agent-composer">
        <div className="oc-agent-compose-fields">
          <textarea
            rows={2}
            value={draft}
            maxLength={4000}
            disabled={blocked}
            placeholder={blocked
              ? "请先处理上方的确认或澄清卡；草稿已保留"
              : busy ? "可以插话或排到本轮之后…" : "让后台 agent 干点什么…"}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Enter" || event.shiftKey) return;
              event.preventDefault();
              if (busy) void sendControl("steer");
              else void sendNew();
            }}
          />
          <div className="oc-agent-options" aria-label="固定运行环境">
            固定后端：常驻 Hermes · 完整工具面 · /workspace
          </div>
        </div>
        <div className="oc-agent-actions">
          {!busy && (
            <button type="button" className="oc-btn action-primary" disabled={!canSend}
              onClick={() => void sendNew()} aria-label="发送">
              <Send size={13} aria-hidden />发送
            </button>
          )}
          {busy && (
            <>
              <button type="button" className="oc-btn" disabled={!canControl || controlBusy != null}
                onClick={() => void sendControl("steer")} aria-label="插话">
                <CircleSlash2 size={13} aria-hidden />插话
              </button>
              <button type="button" className="oc-btn" disabled={!canControl || controlBusy != null}
                onClick={() => void sendControl("queue")} aria-label="排队">
                <Send size={13} aria-hidden />排队
              </button>
              <button type="button" className="oc-btn" disabled={controlBusy != null}
                onClick={() => void stop()} aria-label="中断">
                <Square size={13} aria-hidden />中断
              </button>
            </>
          )}
        </div>
      </footer>
    </section>
  );
}
