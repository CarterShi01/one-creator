import { useEffect, useRef, useState } from "react";
import { MessageSquare, PanelRightClose, X } from "lucide-react";
import { ApiError, ask, type AskResult } from "../api";
import type { NavKey } from "../nav";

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

const STORE_KEY = "oc-cockpit:chat:v1";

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
    sessionStorage.setItem(STORE_KEY, JSON.stringify(kept));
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
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  /** 当前频道 —— 随创始人切 tab 变,提问时自动带上。 */
  view: NavKey;
  /** 当前选中项(项目 / 领域 / 资源 / 能力原子)的 slug。 */
  selection?: string;
  /** 变一次就把焦点搬进输入框(⌘K 用)。 */
  focusToken: number;
}) {
  const [turns, setTurns] = useState<Turn[]>(loadTurns);
  const [q, setQ] = useState("");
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

  if (!open) {
    return (
      <aside className="oc-chat" data-state="collapsed">
        <button
          type="button"
          onClick={() => onOpenChange(true)}
          className="oc-icon-btn"
          aria-label="展开对话栏(⌘K)"
          title="问系统 —— ⌘K / Ctrl+K"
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
    setQ("");
    setBusy(true);
    setTurns((prev) => saveTurns([...prev, { q: question, a: null, at }]));

    try {
      const result = await ask(question, at);
      setTurns((prev) => saveTurns(prev.map((t, i) => (i === prev.length - 1 ? { ...t, a: result } : t))));
    } catch (err) {
      const message = messageFor(err);
      setTurns((prev) => saveTurns(prev.map((t, i) => (i === prev.length - 1 ? { ...t, error: message } : t))));
    } finally {
      setBusy(false);
    }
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
          问系统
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

      <div className="oc-chat-log" ref={logRef}>
        {turns.length === 0 && (
          <div className="grid gap-2 text-[12px]" style={{ color: "var(--muted)" }}>
            <p className="m-0">
              它知道你现在在看哪个频道、选中了什么 —— 直接问「这块现在怎么样」就行,不用重复说。
            </p>
            <p className="m-0">
              答案只来自**元数据快照**:有状态、计数与引用,没有记忆正文与凭据。
            </p>
          </div>
        )}

        {turns.map((t, i) => (
          <article key={i} className="oc-chat-turn">
            <div className="oc-chat-q">{t.q}</div>

            {t.a == null && !t.error && (
              <p className="m-0" style={{ color: "var(--muted)" }}>
                思考中…
              </p>
            )}

            {t.error && (
              <p className="m-0" style={{ color: "var(--warn)" }}>
                {t.error}
              </p>
            )}

            {t.a && (
              <>
                <div className="oc-chat-a">{t.a.answer}</div>

                {t.a.jumps.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {t.a.jumps.map((j) => (
                      <a
                        key={j.href}
                        href={j.href}
                        className="rounded-[5px] border px-2 py-1 text-[11px]"
                        style={{ borderColor: "var(--line2)", color: "var(--accent)" }}
                      >
                        {j.label}
                      </a>
                    ))}
                  </div>
                )}

                {/*
                  证据边界摆在人眼前 —— 这不是免责声明,是在告诉创始人**这份答案能看到什么**。
                  走了咨询路的要显式标出来:那条路上的答案来自私域一个具名 profile,
                  与"只读快照"的证据边界完全不同,混在一起读会高估或低估它。
                */}
                <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
                  {t.a.consulted
                    ? `由私域 ${t.a.consulted.profile} 回答(${t.a.consulted.task})`
                    : "只来自快照 —— 快照是 metadata,不含记忆正文与凭据"}
                  {t.a.triage_fallback && " · 已降级为直答"}
                </p>
              </>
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
          placeholder="问这个频道的事…"
          aria-label="问系统"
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
          问
        </button>
      </form>
    </aside>
  );
}
