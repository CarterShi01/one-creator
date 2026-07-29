import { useEffect, useRef, useState } from "react";
import { MessageSquare, PanelRightClose, X } from "lucide-react";
import { ApiError, ask, compileChange, compileRun, confirmChange, confirmRun, type AskResult } from "../api";
import type { NavKey } from "../nav";
import type { AskMode } from "../../../contract/consult";
import type { ChangeDraftResult, InteractionResult, RunDraftResult } from "../../../contract/interaction";
import type { AuditStatus, ChangeReceipt as ChangeReceiptData, RunReceipt as RunReceiptData } from "../../../contract/receipt";
import { AnswerProvenance } from "./AnswerProvenance";
import { ChangeDraft } from "./ChangeDraft";
import { ChangeReceipt } from "./ChangeReceipt";
import { ConsultMode } from "./ConsultMode";
import { InteractionModeSwitch, type InteractionMode } from "./InteractionMode";
import { RouteCard } from "./RouteCard";
import { RunDraft } from "./RunDraft";
import { RunReceipt } from "./RunReceipt";
import { AuditStatusView } from "./AuditStatus";
import type { BotRun } from "../../../contract/bot-run";
import type { UiActionCall, UiActionProposal, UiActionResult } from "../../../contract/ui-action";
import { createBotRun, transitionBotRun } from "../bot/run-machine";

/**
 * 常驻对话栏 —— shell 级右侧栏,跨全部频道常驻(2026-07-27 裁决)。
 *
 * ## 「bot 不占带宽」这条原则**没有被推翻**
 * `docs/design/opc-cockpit.md` §2 原则四是「目的性优先于陪伴」,原实现是召唤式 palette。
 * 现在改成常驻,但**默认收起** —— 实现从"完全不在"变成"默认收起",约束本身不变:
 *
 *   **常驻的是入口,不是信息流。**
 *
 * 由此推出四条红线(改这个文件前先读):
 * 1. 默认安静:不显示未读、不弹提示、**不主动说话**。
 * 2. 收起态只有一个图标,**不挂任何计数徽标** —— 徽标语义属于真相域
 *    (见 `nav.ts` 对 GUIDES 那条纪律),对话栏不持真相,它没有资格挂数字。
 * 3. 不做通知中心:任何"有 N 条新消息"的冲动,归消息甲板。
 * 4. 展开是创始人的主动动作,且这个动作被记住(localStorage),不每次重置。
 *
 * ## 它比 tab 强在哪:上下文感知
 * 对话栏知道**当前频道 + 当前选中项**,每次提问自动带上"我在看什么"。
 * 这不只是省打字 —— 两阶段分诊器本来要**从自然语言猜 scope**,现在它不用猜了。
 * 这是「上下文编译器」的字面实现,也正是 tab / 召唤式 palette 做不到的
 * (切过去当前上下文就没了)。
 *
 * ## 会话历史
 * 存 `sessionStorage` 且**双上限**(条数 + 字节),关标签即失 —— 不新增后端持久化面。
 * ★ 后端 `profile_ask` 仍是**单次无状态**:每次调用都会写进那个 profile 的记忆且关不掉
 * (ADR 0075 §6),逐轮把历史灌回去 = 污染面随轮数线性放大。
 * 所以历史只在**这一侧**用来给人看,不回灌给模型。
 */

const STORE_KEY = "oc-cockpit:intent-rail:v2";

/** 会话双上限。条数管"翻起来还找得到",字节管"别把 sessionStorage 撑爆"。 */
const MAX_TURNS = 20;
const MAX_BYTES = 64 * 1024;

/** 客户端长度上限只是 UX 兜底,**权威在服务端** `config.llm.maxQuestionChars`。 */
const MAX_QUESTION_CHARS = 500;

interface Turn {
  q: string;
  /** 未答完时为 null —— 与"答了一句空话"要分得开。 */
  a: AskResult | null;
  error?: string;
  /** 提问时创始人在看什么。留档是为了让翻历史的人知道那句答案的前提。 */
  at: { view: NavKey; selection?: string };
  mode: AskMode;
  intent: InteractionMode;
  interaction?: InteractionResult;
  receipt?: ChangeReceiptData;
  runReceipt?: RunReceiptData;
  botRun?: BotRun;
}

function messageFor(err: unknown): string {
  if (!(err instanceof ApiError)) return err instanceof Error ? err.message : String(err);
  const said = typeof err.detail === "string" ? err.detail : null;
  if (err.status === 429) return `${said ?? "问得太频繁"} —— 面板只读部分不受影响`;
  if (err.status === 400) return said ?? "这个问题服务端没收下";
  if (err.status === 502) return "bot 暂时没答上来(未配 LLM 或后端不可用)";
  return said ?? err.message;
}

function loadTurns(): Turn[] {
  try {
    const raw = sessionStorage.getItem(STORE_KEY);
    const arr = raw ? (JSON.parse(raw) as unknown) : null;
    return Array.isArray(arr) ? (arr as Turn[]) : [];
  } catch {
    return []; // 存坏了就当空 —— 会话历史是便利,不该因为它打不开而挡住提问
  }
}

/** 先裁条数、再裁字节。两个上限都从**旧的那头**砍,新的永远留得住。 */
function saveTurns(turns: Turn[]): Turn[] {
  let kept = turns.slice(-MAX_TURNS);
  while (kept.length > 1 && JSON.stringify(kept).length > MAX_BYTES) kept = kept.slice(1);
  try {
    const persisted = kept.map((turn) => turn.botRun
      && (turn.botRun.state === "awaiting_consent" || turn.botRun.state === "running")
      ? { ...turn, botRun: undefined }
      : turn);
    sessionStorage.setItem(STORE_KEY, JSON.stringify(persisted));
  } catch {
    /* 存不下不影响本次对话 */
  }
  return kept;
}

export function ChatRail({
  open,
  onOpenChange,
  view,
  selection,
  focusToken,
  onRecordWritten,
  onUiAction,
  readOnly = false,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  /** 当前频道 —— 随创始人切 tab 变,提问时自动带上。 */
  view: NavKey;
  /** 当前选中项(项目 / 领域 / 资源 / 能力原子)的 slug。 */
  selection?: string;
  /** 变一次就把焦点搬进输入框(⌘K 用)。 */
  focusToken: number;
  onRecordWritten?: () => void;
  onUiAction: (call: UiActionCall) => Promise<UiActionResult>;
  readOnly?: boolean;
}) {
  const [turns, setTurns] = useState<Turn[]>(loadTurns);
  const [q, setQ] = useState("");
  const [mode, setMode] = useState<AskMode>("auto");
  const [intent, setIntent] = useState<InteractionMode>("ask");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);

  // ⌘K:展开 + 聚焦。肌肉记忆不丢 —— 它以前是"召唤 palette",现在是"把光标放进对话栏"。
  useEffect(() => {
    if (focusToken === 0) return;
    onOpenChange(true);
    // 展开是同一帧的状态更新,输入框此时还没挂上,下一帧再抢焦点
    const t = window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => window.clearTimeout(t);
  }, [focusToken, onOpenChange]);

  // 新一轮落地后滚到底。只在条数变时滚,不在每次渲染滚 —— 否则人往上翻历史会被拽回来
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [turns.length]);

  useEffect(() => {
    if (!readOnly) return;
    setIntent("ask");
    setMode("snapshot");
  }, [readOnly]);

  if (!open) {
    return (
      <aside className="oc-chat" data-state="collapsed">
        <button
          type="button"
          onClick={() => onOpenChange(true)}
          className="oc-icon-btn"
          aria-label="展开 OC 助手(⌘K)"
          title="问系统或生成变更草案 —— ⌘K / Ctrl+K"
        >
          <MessageSquare size={16} aria-hidden />
        </button>
        {/*
          ★ 这里**没有**计数徽标,而且不能加。
          徽标语义属于真相域(nav.ts),对话栏不持真相;
          挂个数字上去,它立刻从"入口"变成"信息流",原则四当场失守。
        */}
      </aside>
    );
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const question = q.trim();
    if (!question || busy) return;

    const at = selection ? { view, selection } : { view };
    const turnIntent = readOnly ? "ask" : intent;
    const turnMode = readOnly ? "snapshot" : turnIntent === "manage-infra" ? "infra-manage" : mode;
    setQ("");
    setBusy(true);
    setTurns((prev) => saveTurns([...prev, { q: question, a: null, at, mode: turnMode, intent: turnIntent }]));

    try {
      if (turnIntent === "change") {
        const interaction = await compileChange(question, at);
        setTurns((prev) =>
          saveTurns(prev.map((turn, index) => (index === prev.length - 1 ? { ...turn, interaction } : turn))),
        );
      } else if (turnIntent === "delegate") {
        const interaction = await compileRun(question, at);
        setTurns((prev) =>
          saveTurns(prev.map((turn, index) => (index === prev.length - 1 ? { ...turn, interaction } : turn))),
        );
      } else {
        const result = await ask(question, at, turnMode);
        if (result.audit?.state === "recorded") onRecordWritten?.();
        setTurns((prev) =>
          saveTurns(prev.map((turn, index) => (index === prev.length - 1 ? { ...turn, a: result } : turn))),
        );
      }
    } catch (err) {
      const message = messageFor(err);
      setTurns((prev) =>
        saveTurns(prev.map((turn, index) => (index === prev.length - 1 ? { ...turn, error: message } : turn))),
      );
    } finally {
      setBusy(false);
    }
  }

  async function applyDraft(index: number, draft: ChangeDraftResult): Promise<ChangeReceiptData> {
    const receipt = await confirmChange(draft);
    if (receipt.audit?.state === "recorded") onRecordWritten?.();
    setTurns((prev) =>
      saveTurns(prev.map((turn, turnIndex) => (turnIndex === index ? { ...turn, receipt } : turn))),
    );
    return receipt;
  }

  async function applyRunDraft(index: number, draft: RunDraftResult): Promise<RunReceiptData> {
    const receipt = await confirmRun(draft);
    if (receipt.audit?.state === "recorded") onRecordWritten?.();
    setTurns((prev) =>
      saveTurns(prev.map((turn, turnIndex) => (turnIndex === index ? { ...turn, runReceipt: receipt } : turn))),
    );
    return receipt;
  }

  async function applySuggestedAction(index: number, proposal: UiActionProposal): Promise<void> {
    let run = transitionBotRun(createBotRun(proposal), { type: "consent", at: new Date().toISOString() });
    setTurns((prev) => saveTurns(prev.map((turn, turnIndex) => turnIndex === index ? { ...turn, botRun: run } : turn)));
    const result = await onUiAction(proposal.call);
    run = transitionBotRun(run, result.state === "succeeded"
      ? { type: "effect-succeeded", at: new Date().toISOString(), result }
      : { type: "effect-failed", at: new Date().toISOString(), result });
    setTurns((prev) => saveTurns(prev.map((turn, turnIndex) => turnIndex === index ? { ...turn, botRun: run } : turn)));
  }

  function updateAudit(index: number, field: "answer" | "change" | "run", audit: AuditStatus) {
    setTurns((prev) => saveTurns(prev.map((turn, turnIndex) => {
      if (turnIndex !== index) return turn;
      if (field === "answer" && turn.a) return { ...turn, a: { ...turn.a, audit } };
      if (field === "change" && turn.receipt) return { ...turn, receipt: { ...turn.receipt, audit } };
      if (field === "run" && turn.runReceipt) return { ...turn, runReceipt: { ...turn.runReceipt, audit } };
      return turn;
    })));
    if (audit.state === "recorded") onRecordWritten?.();
  }

  return (
    <aside className="oc-chat" data-state="expanded" aria-label="对话栏">
      <header
        className="flex flex-none items-center gap-2 border-b px-3 py-2"
        style={{ borderColor: "var(--line)" }}
      >
        <span
          className="h-[7px] w-[7px] flex-none rounded-full"
          style={{ background: "var(--accent)", boxShadow: "0 0 0 4px var(--accent-ghost)" }}
          aria-hidden
        />
        <span className="min-w-0 flex-1 truncate text-[12px]" style={{ color: "var(--ink-dim)" }}>
          OC 助手
          <span className="mono ml-1.5 text-[11px]" style={{ color: "var(--muted)" }}>
            {selection ? `${view}/${selection}` : view}
          </span>
        </span>
        {turns.length > 0 && (
          <button
            type="button"
            onClick={() => {
              setTurns([]);
              try {
                sessionStorage.removeItem(STORE_KEY);
              } catch {
                /* ignore */
              }
            }}
            className="oc-icon-btn"
            aria-label="清空这段对话"
            title="清空(会话历史只存在这个标签页里)"
          >
            <X size={14} aria-hidden />
          </button>
        )}
        <button
          type="button"
          onClick={() => onOpenChange(false)}
          className="oc-icon-btn"
          aria-label="收起对话栏"
          title="收起"
        >
          <PanelRightClose size={15} aria-hidden />
        </button>
      </header>

      {!readOnly && <InteractionModeSwitch value={intent} onChange={setIntent} disabled={busy} />}
      {!readOnly && intent === "ask" && <ConsultMode value={mode} onChange={setMode} disabled={busy} />}
      {readOnly && <div className="px-3 py-2 text-[11px]" style={{ color: "var(--muted)" }}>共享快照 · 只读快答</div>}

      <div className="oc-chat-log" ref={logRef}>
        {turns.length === 0 && (
          <div className="grid gap-2 text-[12px]" style={{ color: "var(--muted)" }}>
            <p className="m-0">
              它知道你现在在看哪个频道、选中了什么 —— 直接问「这块现在怎么样」就行,不用重复说。
            </p>
            <p className="m-0">
              {readOnly
                ? "回答只来自你获准看到的共享项目 metadata。"
                : "快答只读 metadata;修改先生成草案;管理基建会由 infra-manager 直接写 Infra as-code。"}
            </p>
          </div>
        )}

        {turns.map((turn, index) => (
          <article key={index} className="oc-chat-turn">
            <div className="oc-chat-q">{turn.q}</div>

            {turn.a == null && !turn.interaction && !turn.error && (
              <p className="m-0" style={{ color: "var(--muted)" }}>
                {turn.intent === "change"
                  ? "正在把原话编译成可审草案…"
                  : turn.intent === "manage-infra"
                    ? "正在交给 infra-manager 直接管理…"
                  : turn.intent === "delegate"
                    ? "正在判断能否安全落成 Hermes 执行卡…"
                  : turn.mode === "project-review"
                    ? "正在请 project-learner 复盘…"
                    : turn.mode === "team-consult"
                      ? "正在请 team-consult 分析…"
                      : turn.mode === "snapshot"
                        ? "正在读取快照…"
                        : "正在分诊…"}
              </p>
            )}

            {turn.error && (
              <p className="m-0" style={{ color: "var(--warn)" }}>
                {turn.error}
              </p>
            )}

            {turn.a && (
              <>
                <div className="oc-chat-a">{turn.a.answer}</div>

                {turn.a.jumps.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {turn.a.jumps.map((jump) => (
                      <a
                        key={jump.href}
                        href={jump.href}
                        className="rounded-[5px] border px-2 py-1 text-[11px]"
                        style={{ borderColor: "var(--line2)", color: "var(--accent)" }}
                      >
                        {jump.label}
                      </a>
                    ))}
                  </div>
                )}

                {/*
                  证据边界摆在人眼前 —— 这不是免责声明,是在告诉创始人**这份答案能看到什么**。
                  走了咨询路的要显式标出来:那条路上的答案来自私域一个具名 profile,
                  与"只读快照"的证据边界完全不同,混在一起读会高估或低估它。
                */}
                <AnswerProvenance result={turn.a} />
                {(turn.a.semantic_refs?.length || turn.a.dynamic_context?.length) && (
                  <details className="mt-1 text-[11px]" style={{ color: "var(--muted)" }}>
                    <summary className="cursor-pointer">本条依据</summary>
                    <div className="mt-1 grid gap-1">
                      {turn.a.semantic_refs?.map((ref) => (
                        <div key={ref.id}>
                          <span className="mono" style={{ color: "var(--accent)" }}>{ref.id}</span>
                          <span> · {ref.title} · {ref.implementation_status}/{ref.deployment_status}</span>
                        </div>
                      ))}
                      {turn.a.dynamic_context?.map((ref) => (
                        <div key={ref.ref}>
                          <span className="mono" style={{ color: "var(--accent)" }}>{ref.ref}</span>
                          {ref.truncated && <span> · 已截断</span>}
                          {(ref.unresolved_ref_count ?? 0) > 0 && <span> · 含未解析外部引用</span>}
                        </div>
                      ))}
                    </div>
                  </details>
                )}
                {(turn.a.suggested_actions?.length ?? 0) > 0 && !turn.botRun && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {turn.a.suggested_actions?.map((proposal) => (
                      <button
                        key={proposal.id}
                        type="button"
                        className="oc-btn"
                        title={proposal.description}
                        onClick={() => void applySuggestedAction(index, proposal)}
                      >
                        {proposal.label}
                      </button>
                    ))}
                  </div>
                )}
                {turn.botRun && (
                  <p
                    className="m-0 mt-1 text-[11px]"
                    style={{ color: turn.botRun.state === "failed" ? "var(--warn)" : "var(--muted)" }}
                  >
                    {turn.botRun.state === "running" ? "正在操作页面…" : turn.botRun.result?.observation ?? turn.botRun.state}
                  </p>
                )}
                <AuditStatusView audit={turn.a.audit} onChange={(audit) => updateAudit(index, "answer", audit)} />
                {!readOnly && <div className="mt-1 flex flex-wrap gap-1.5">
                  {!turn.a.consulted && (
                    <button
                      type="button"
                      className="oc-btn"
                      onClick={() => {
                        setQ(turn.q);
                        setMode("project-review");
                        setIntent("ask");
                      }}
                    >
                      深入复盘
                    </button>
                  )}
                  {turn.a.consulted && turn.mode !== "infra-manage" && (
                    <button
                      type="button"
                      className="oc-btn"
                      onClick={() => {
                        setQ(`根据这条建议提出具体变更:${turn.a?.answer ?? ""}`.slice(0, MAX_QUESTION_CHARS));
                        setIntent("change");
                      }}
                    >
                      按这个做
                    </button>
                  )}
                </div>}
              </>
            )}

            {turn.interaction?.type === "clarify" && (
              <p className="m-0" style={{ color: "var(--ink-dim)" }}>{turn.interaction.question}</p>
            )}
            {turn.interaction?.type === "rejected" && (
              <p className="m-0" style={{ color: "var(--warn)" }}>{turn.interaction.reason}</p>
            )}
            {turn.interaction?.type === "change_draft" && !turn.receipt && (
              <ChangeDraft draft={turn.interaction} onConfirm={(draft) => applyDraft(index, draft)} />
            )}
            {turn.receipt && (
              <ChangeReceipt receipt={turn.receipt} onAuditChange={(audit) => updateAudit(index, "change", audit)} />
            )}
            {turn.interaction?.type === "run_draft" && !turn.runReceipt && (
              <RunDraft draft={turn.interaction} onConfirm={(draft) => applyRunDraft(index, draft)} />
            )}
            {turn.interaction?.type === "route" && <RouteCard route={turn.interaction} />}
            {turn.runReceipt && (
              <RunReceipt receipt={turn.runReceipt} onAuditChange={(audit) => updateAudit(index, "run", audit)} />
            )}
          </article>
        ))}
      </div>

      <form
        onSubmit={submit}
        className="flex flex-none items-center gap-2 border-t px-3 py-2.5"
        style={{ borderColor: "var(--line)" }}
      >
        <input
          ref={inputRef}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          maxLength={MAX_QUESTION_CHARS}
          placeholder={intent === "ask"
            ? "问这个频道的事…"
            : intent === "change"
              ? "描述你要修改什么…"
              : intent === "manage-infra"
                ? "描述要直接管理的基础设施…"
                : "描述一张可独立验收的 Hermes 执行卡…"}
          aria-label={intent === "ask"
            ? "问系统"
            : intent === "change"
              ? "修改系统"
              : intent === "manage-infra"
                ? "管理基建"
                : "派 Hermes 执行卡"}
          className="w-full border-0 bg-transparent outline-none text-[13px]"
          style={{ color: "var(--ink)" }}
        />
        {/*
          显式 submit 按钮:不能只靠隐式提交 —— 无 submit 按钮的表单里按 Enter
          在不同浏览器行为不一致(实测本机就不触发)。键盘全程可用不能寄望于浏览器的隐式行为。
        */}
        <button
          type="submit"
          disabled={!q.trim() || busy}
          className="flex-none rounded-lg border px-2.5 py-1 text-xs disabled:opacity-40"
          style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
        >
          {busy
            ? "处理中…"
            : intent === "ask"
              ? "问"
              : intent === "change"
                ? "生成草案"
                : intent === "manage-infra"
                  ? "直接执行"
                  : "生成执行卡草案"}
        </button>
      </form>
    </aside>
  );
}
