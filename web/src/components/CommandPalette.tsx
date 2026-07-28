import { useEffect, useRef, useState } from "react";
import { ApiError, ask, type AskResult } from "../api";
import { DOMAINS, GUIDES, LIFECYCLE, type NavKey } from "../nav";

/**
 * 导航 palette(⌘P)—— **召唤式**。
 *
 * ★ 2026-07-27 拆职:问答搬去了**常驻对话栏**(`ChatRail.tsx`,⌘K)。
 *   拆的理由不是审美:这两件事的**代价结构完全不同** ——
 *   导航是确定性的、即时的、不花钱;问答要等模型、要计配额、可能 429。
 *   合在一个入口里,人每次按下去前都得先在心里分一次类。
 *   而且旧实现每次打开都 `setQ("")` 清空 —— 对导航是对的(残留查询会把列表过滤空),
 *   对问答是灾难(上一句答案当场消失)。一个组件满足不了两种寿命。
 *
 * 它仍保留一个问答入口作为**降级路径**(窄屏 / 习惯性先敲 ⌘P 再发现想问东西),
 * 但它没有上下文感知也没有会话 —— 那两样只在对话栏里。
 *
 * 安全语义要摆在人眼前(§9 M5 验收):答案区脚注写死"只来自快照、不含记忆正文与凭据"。
 *   → 原文写的是"不回连私域"。ADR 0072 后面板本身就是穿隧道取数的,那句话作为整体描述已不成立;
 *     但“看不到记忆正文”仍属实(实测:快照全文无 content/excerpt/body 任一字段)。
 *     摆在人眼前的安全声明宁可说得窄,不能说错。
 *
 * a11y:Esc 关 · 焦点陷阱 · 全程键盘可达。
 */
/**
 * 服务端已用 `error` 码把"为什么没答上来"分好类,这里只翻成人话。
 * `ApiError.detail` 就是服务端写好的那句人话(见 api.ts 的 `call`),优先用它。
 */
function messageFor(err: unknown): string {
  if (!(err instanceof ApiError)) return err instanceof Error ? err.message : String(err);

  const said = typeof err.detail === "string" ? err.detail : null;
  if (err.status === 429) return `${said ?? "问得太频繁"} —— 面板只读部分不受影响`;
  if (err.status === 400) return said ?? "这个问题服务端没收下";
  if (err.status === 502) return "bot 暂时没答上来(未配 LLM 或后端不可用)";
  return said ?? err.message;
}

/** 客户端长度上限只是 UX 兜底,**权威在服务端** `config.llm.maxQuestionChars`。 */
const MAX_QUESTION_CHARS = 500;

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  onCompose,
  partner = false,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (key: NavKey) => void;
  /** 唤起意图撰写器 —— 公网面板唯一被允许的"写"(team/memory 提案)。 */
  onCompose?: () => void;
  partner?: boolean;
}) {
  const [q, setQ] = useState("");
  const [state, setState] = useState<
    { kind: "idle" } | { kind: "thinking" } | { kind: "answer"; result: AskResult } | { kind: "error"; message: string }
  >({ kind: "idle" });

  const inputRef = useRef<HTMLInputElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    // 每次召唤都是干净的一次:残留上次的查询会把导航列表过滤空,看起来像坏了
    setQ("");
    setState({ kind: "idle" });
    inputRef.current?.focus();
  }, [open]);

  // 焦点陷阱:Tab 在面板内循环,不跑到底下的座舱里去
  useEffect(() => {
    if (!open) return;

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key !== "Tab" || !boxRef.current) return;

      const focusable = boxRef.current.querySelectorAll<HTMLElement>(
        'input, button, a[href], [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable.length) return;

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  // 导航项:输入即过滤,不必等 LLM —— 导航是确定性的,不该为它付一次模型往返
  // 接入页也进来:新人最可能的第一个动作就是 ⌘K 搜"接入",搜不到就得去扫左栏。
  const available = partner
    ? [...LIFECYCLE, ...DOMAINS.filter((domain) => domain.key === "projects")]
    : [...LIFECYCLE, ...DOMAINS, ...GUIDES];
  const navMatches = available.filter((d) => !q.trim() || d.label.includes(q.trim()));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const question = q.trim();
    if (!question) return;

    setState({ kind: "thinking" });
    try {
      setState({ kind: "answer", result: await ask(question) });
    } catch (err) {
      setState({ kind: "error", message: messageFor(err) });
    }
  }

  return (
    <div
      className="fixed inset-0 grid place-items-start justify-center pt-[78px]"
      style={{ background: "rgba(0,0,0,.42)" }}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        ref={boxRef}
        role="dialog"
        aria-modal="true"
        aria-label="命令面板"
        className="w-[min(640px,calc(100vw-28px))] overflow-hidden rounded-xl border"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", boxShadow: "0 30px 80px -40px rgba(0,0,0,.8)" }}
      >
        <form onSubmit={submit} className="flex items-center gap-2.5 border-b px-4 py-3" style={{ borderColor: "var(--line)" }}>
          <span
            className="h-[7px] w-[7px] flex-none rounded-full"
            style={{ background: "var(--accent)", boxShadow: "0 0 0 4px var(--accent-ghost)" }}
          />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            maxLength={MAX_QUESTION_CHARS}
            placeholder="跳到哪里…(问系统请用右侧对话栏 ⌘K)"
            aria-label="导航或问系统"
            className="w-full border-0 bg-transparent outline-none"
            style={{ color: "var(--ink)" }}
          />
          {/*
            显式 submit 按钮:不能只靠隐式提交(无 submit 按钮的表单里按 Enter,
            不同浏览器行为不一致 —— 实测本机就不触发)。§9 M5 要求键盘全程可用,
            这条不能寄望于浏览器的隐式行为。
          */}
          <button
            type="submit"
            disabled={!q.trim() || state.kind === "thinking"}
            className="flex-none rounded-lg border px-2.5 py-1 text-xs disabled:opacity-40"
            style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
          >
            问
          </button>
          <kbd className="mono flex-none rounded-[5px] border px-1.5 py-0.5 text-[11px]" style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}>
            Esc
          </kbd>
        </form>

        <div className="px-4 pt-3 pb-4">
          {onCompose && <div className="mb-3 grid gap-1">
            <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
              动作
            </span>
            <button
              type="button"
              onClick={onCompose}
              className="rounded-lg px-2 py-1.5 text-left"
              style={{ color: "var(--ink-dim)" }}
            >
              记一条到大脑(项目记忆 / 团队)
            </button>
          </div>}

          {navMatches.length > 0 && (
            <div className="mb-3 grid gap-1">
              <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
                导航
              </span>
              {navMatches.map((d) => (
                <button
                  key={d.key}
                  type="button"
                  onClick={() => {
                    onNavigate(d.key);
                    onClose();
                  }}
                  className="rounded-lg px-2 py-1.5 text-left"
                  style={{ color: "var(--ink-dim)" }}
                >
                  去 {d.label}
                </button>
              ))}
            </div>
          )}

          {state.kind === "thinking" && <p className="m-0" style={{ color: "var(--muted)" }}>思考中…</p>}

          {state.kind === "error" && (
            <div className="grid gap-2">
              <p className="m-0" style={{ color: "var(--warn)" }}>
                {state.message}
              </p>
              <button
                type="button"
                onClick={() => {
                  onNavigate("home");
                  onClose();
                }}
                className="w-fit rounded-lg border px-2.5 py-1.5 text-xs"
                style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
              >
                试试直接去消息甲板
              </button>
            </div>
          )}

          {state.kind === "answer" && (
            <div style={{ color: "var(--ink-dim)" }}>
              <p className="m-0 whitespace-pre-wrap">{state.result.answer}</p>

              {state.result.jumps.length > 0 && (
                <div className="my-3 flex flex-wrap gap-2">
                  {state.result.jumps.map((j) => (
                    <a
                      key={j.href}
                      href={j.href}
                      className="rounded-lg border px-2.5 py-1.5 text-xs"
                      style={{ borderColor: "var(--line2)", color: "var(--accent)" }}
                    >
                      {j.label}
                    </a>
                  ))}
                </div>
              )}

              <p
                className="m-0 border-t border-dashed pt-2.5 text-[11px]"
                style={{ borderColor: "var(--line)", color: "var(--muted)" }}
              >
                答案只来自快照 —— 快照是 metadata,不含记忆正文与凭据
                {state.result.sources_used.length > 0 && ` · 用到的源:${state.result.sources_used.join(" · ")}`}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
