import { useState } from "react";
import {
  AlertTriangle, CheckCircle2, CircleSlash2, LoaderCircle, Send, Square, Terminal, Wrench,
} from "lucide-react";
import type { AgentApprovalChoice } from "../../../contract/agent";
import { isTerminal, useAgentRun, type ToolCard } from "../agent/useAgentRun";

/**
 * AgentChat —— 后台 Hermes agent 的对话面。
 *
 * 总原则(`one-creator/docs/design/agent-relay.md` §0):**座舱只做页面导航与讲解;
 * 其余一切「问 OC / 让 OC 干活」经 MCP 路由到后台** —— 后台拥有一切数据与全部工具。
 * 这里跑的是**真的那个 agent**(shell / 文件 / MCP / 子 agent),不是 panel 侧的小编排器。
 *
 * 体感对齐 hermes-webui chat:流式正文、工具卡、审批卡、澄清卡、中断/插话。
 * 差别只在链路 —— webui 是进程内直调,这里是 remote 经 Gateway。
 *
 * ★ **不做**:YOLO / skip-all、`always`(永久允许)。它们写的是跨会话持久放宽,
 * 在公网面上不可接受(设计文档 §4.2)。
 */

/** 组合器主动作 —— 抄 webui `getComposerPrimaryAction()` 的状态机。 */
type Primary = "send" | "stop" | "steer" | "disabled";

function primaryAction(busy: boolean, hasText: boolean, blocked: boolean): Primary {
  if (blocked) return "disabled";          // 审批/澄清卡占据交互,先答它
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
   * 由某个 L1 行动发起时传它 —— 行动自带的 `prompt` 会作为**本轮开场**送给后台。
   * 不传 = 自由提问(行动面默认那一档)。
   *
   * ★ prompt 来自 `ACTION_FLOW_CATALOG` 这张**构建期闭集**,不是用户可编的字段
   * (契约 §7.1:能运行时注册行动 = 任意 prompt 注入面)。
   */
  flow?: { id: string; label: string; prompt?: string; skill?: string };
  /** 当前视野/选中对象 —— 白捡的 provenance,让后台知道你在看什么。 */
  context?: { view?: string; selection?: string };
} = {}) {
  const { state, busy, start, stop, approve, clarify, say } = useAgentRun();
  const [draft, setDraft] = useState("");
  const [clarifyDraft, setClarifyDraft] = useState("");

  const blocked = state.approval != null || state.clarify != null;
  const primary = primaryAction(busy, draft.trim().length > 0, blocked);

  /** 行动的开场白 = flow.prompt + 现场上下文 + 人补的那句话。 */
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
      // 不打断:后台在下一个工具边界注入这句话。
      setDraft("");
      await say(text, "steer");
    } else if (primary === "stop") {
      await stop();
    }
  };

  return (
    <section className="oc-agent" aria-label="后台 agent 对话">
      <div className="oc-agent-body">
        {/* 中继失败 ≠ run 失败。四种分开报 —— 糊成一句会让人往错方向排查。 */}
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

        {/* 正文是 agent 的真实输出 —— 当**不可信数据**渲染(React 默认转义),不注入 HTML。 */}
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
            {/* 「永久允许 / YOLO」刻意不提供 —— 见组件头部。 */}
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
