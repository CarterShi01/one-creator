import { useState } from "react";
import {
  AlertTriangle, CheckCircle2, CircleSlash2, LoaderCircle, Send, Square, Terminal, Wrench,
} from "lucide-react";
import type { AgentApprovalChoice } from "../../../contract/agent";
import { isTerminal, useAgentRun, type ToolCard } from "../agent/useAgentRun";

/**
 * AgentChat: the conversation surface for a backend Hermes agent.
 *
 * The overarching principle: the cockpit only navigates pages and
 * explains; everything else routes through MCP to the backend, which
 * holds all data and every tool. What runs here is the real agent —
 * shell, files, MCP, sub-agents — not a small panel-side orchestrator.
 *
 * The feel matches an established chat product: streaming text, tool
 * cards, approval cards, clarification cards, interrupt/steer. The only
 * difference is the transport — that one calls in-process, this one is
 * remote through the gateway.
 *
 * Deliberately does not offer YOLO/skip-all or an always-approve option.
 * Both write a persistent cross-session relaxation, unacceptable on the
 * public side.
 */

/** The composer's primary action, mirroring an established state machine
 for the same behavior. */
type Primary = "send" | "stop" | "steer" | "disabled";

function primaryAction(busy: boolean, hasText: boolean, blocked: boolean): Primary {
  if (blocked) return "disabled";          // an approval or clarification card takes over interaction, must be
// answered first
  if (busy) return hasText ? "steer" : "stop";
  return hasText ? "send" : "disabled";
}

const RELAY_HINT: Record<string, string> = {
  "gateway-not-configured": "后台运行时未接入 —— OC_HERMES_GATEWAY_URL 没配。",
  "gateway-unauthorized": "后台拒绝鉴权 —— API_SERVER_KEY 多半为空。",
  "gateway-unreachable": "够不到后台运行时(8642 只在内网可达)。",
  "brain-unreachable": "够不到私域大脑 —— 隧道断了。",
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

export function AgentChat({ flow, context }: {
  /**
   * Passed when started from an L1 action — the action's own prompt is
   * sent as this turn's opening line to the backend. Omitted means free-form
   * asking, the action plane's default tab.
   *
   * The prompt comes from a build-time closed set of action flows, never a
   * user-editable field — allowing runtime action registration would be an
   * arbitrary prompt-injection surface.
   */
  flow?: { id: string; label: string; prompt?: string; skill?: string };
  /** The current view/selection, free provenance letting the backend know
  what you're looking at. */
  context?: { view?: string; selection?: string };
} = {}) {
  const { state, busy, start, stop, approve, clarify, say } = useAgentRun();
  const [draft, setDraft] = useState("");
  const [clarifyDraft, setClarifyDraft] = useState("");

  const blocked = state.approval != null || state.clarify != null;
  const primary = primaryAction(busy, draft.trim().length > 0, blocked);

  /** An action's opening line: the flow's own prompt plus live context
  plus whatever a person adds. */
  const compose = (text: string): string => {
    if (!flow?.prompt) return text;
    const where = context?.view
      ? `\n\n(当前在「${context.view}」页${context.selection ? `,选中 ${context.selection}` : ""})`
      : "";
    return `${flow.prompt}${where}${text ? `\n\n创始人补充:${text}` : ""}`;
  };

  const submit = async (): Promise<void> => {
    const text = draft.trim();
    if (primary === "send") {
      setDraft("");
      await start(compose(text));
    } else if (primary === "steer") {
      // does not interrupt — the backend injects this at the next tool boundary
      setDraft("");
      await say(text, "steer");
    } else if (primary === "stop") {
      await stop();
    }
  };

  return (
    <section className="oc-agent" aria-label="后台 agent 对话">
      <div className="oc-agent-body">
        {/* a relay failure is not a run failure. The four cases are reported
            separately — collapsing them into one would send debugging in
            the wrong direction. */}
        {state.relayError && (
          <p className="oc-agent-relayerr" role="alert">
            {RELAY_HINT[state.relayError.code] ?? state.relayError.message}
            <span className="mono"> ({state.relayError.code})</span>
          </p>
        )}

        {state.reasoning && (
          <details className="oc-agent-think">
            <summary>思考</summary>
            <pre className="oc-agent-pre">{state.reasoning}</pre>
          </details>
        )}

        {state.tools.map((card) => <ToolRow key={card.id} card={card} />)}

        {state.progress && !isTerminal(state.status) && (
          <p className="oc-agent-progress">{state.progress}</p>
        )}

        {/* the body is an agent's actual output, rendered as untrusted data
            with default escaping, never injected as HTML. */}
        {state.text && <div className="oc-agent-text">{state.text}</div>}

        {state.error && (
          <p className="oc-agent-relayerr" role="alert">{state.error}</p>
        )}

        {state.unknownEvents > 0 && (
          <p className="oc-agent-unknown">
            收到 {state.unknownEvents} 条本座舱还不认识的事件 —— 后台版本比这里新。
          </p>
        )}

        {state.approval && (
          <div className="oc-agent-ask" role="region" aria-label="待批准">
            <p className="m-0">{state.approval.summary}</p>
            <div className="flex flex-wrap gap-2">
              {state.approval.choices.map((choice) => (
                <button key={choice} type="button" className="oc-btn"
                  onClick={() => void approve(choice as AgentApprovalChoice)}>
                  {choice === "once" ? "允许这次" : choice === "session" ? "本次会话允许" : "拒绝"}
                </button>
              ))}
            </div>
            {/* an always-approve/YOLO option is deliberately not offered —
                see the module docstring. */}
            <p className="oc-agent-note">不提供「永久允许」:它写的是跨会话持久放宽。</p>
          </div>
        )}

        {state.clarify && (
          <div className="oc-agent-ask" role="region" aria-label="待澄清">
            <p className="m-0">{state.clarify.question}</p>
            <textarea rows={2} value={clarifyDraft} maxLength={4000}
              onChange={(e) => setClarifyDraft(e.target.value)} />
            <button type="button" className="oc-btn action-primary"
              disabled={!clarifyDraft.trim()}
              onClick={() => { void clarify(clarifyDraft.trim()); setClarifyDraft(""); }}>
              回答
            </button>
          </div>
        )}
      </div>

      <footer className="oc-agent-composer">
        <textarea
          rows={2}
          value={draft}
          maxLength={500}
          placeholder={busy ? "补一句(不打断,下一个工具边界注入)…" : "让后台 agent 干点什么…"}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void submit(); }
          }}
        />
        <button type="button" className="oc-btn action-primary"
          disabled={primary === "disabled"} onClick={() => void submit()}
          aria-label={primary === "stop" ? "中断" : primary === "steer" ? "插话" : "发送"}>
          {primary === "stop" ? <Square size={13} aria-hidden />
            : primary === "steer" ? <CircleSlash2 size={13} aria-hidden />
            : <Send size={13} aria-hidden />}
          {primary === "stop" ? "中断" : primary === "steer" ? "插话" : "发送"}
        </button>
      </footer>
    </section>
  );
}
