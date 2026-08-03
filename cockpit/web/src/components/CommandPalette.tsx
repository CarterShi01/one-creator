import { useEffect, useRef, useState } from "react";
import type { CockpitSnapshot } from "../../../contract/cockpit.js";
import type { UiActionCall, UiActionResult } from "../../../contract/ui-action.js";
import { buildDestinations, matchDestinations } from "../palette";
import { type NavKey } from "../nav";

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
/** 客户端长度上限只是 UX 兜底,**权威在服务端** `config.llm.maxQuestionChars`。 */
const MAX_QUESTION_CHARS = 500;

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  snapshot,
  onUiAction,
  onCompose,
  partner = false,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (key: NavKey) => void;
  /** 当前快照 —— 目的地索引的来源(项目/目标/角色/基建…全在里面)。 */
  snapshot: CockpitSnapshot;
  /** 与助手、与证据链接**同一个**执行器。不给导航造第二条路。 */
  onUiAction: (call: UiActionCall) => Promise<UiActionResult>;
  /** 唤起意图撰写器 —— 公网面板唯一被允许的"写"(team/memory 提案)。 */
  onCompose?: () => void;
  partner?: boolean;
}) {
  const [q, setQ] = useState("");

  const inputRef = useRef<HTMLInputElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    // 每次召唤都是干净的一次:残留上次的查询会把导航列表过滤空,看起来像坏了
    setQ("");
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

  // 目的地索引:频道 + 快照里每个对象 + 每条枚举型筛选(见 `palette.ts`)。
  // **零模型**——导航是确定性的,不该为它付一次模型往返,也不该被配额挡住。
  const destinations = buildDestinations(snapshot, partner);
  const matches = matchDestinations(destinations, q);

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
        <div className="flex items-center gap-2.5 border-b px-4 py-3" style={{ borderColor: "var(--line)" }}>
          <span
            className="h-[7px] w-[7px] flex-none rounded-full"
            style={{ background: "var(--accent)", boxShadow: "0 0 0 4px var(--accent-ghost)" }}
          />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            maxLength={MAX_QUESTION_CHARS}
            placeholder={`跳到哪里…(${destinations.length} 个目的地;问系统请用右侧对话栏 ⌘K)`}
            aria-label="导航或问系统"
            className="w-full border-0 bg-transparent outline-none"
            style={{ color: "var(--ink)" }}
          />
          <kbd className="mono flex-none rounded-[5px] border px-1.5 py-0.5 text-[11px]" style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}>
            Esc
          </kbd>
        </div>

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

          {matches.length > 0 ? (
            <div className="mb-3 grid gap-1">
              <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
                {q.trim() ? `匹配 ${matches.length}` : "频道"}
              </span>
              {matches.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => {
                    void (async () => {
                      // 按序执行;前一步失败就停,不把后一步的失败归到用户头上
                      for (const call of d.calls) {
                        const result = await onUiAction(call);
                        if (result.state !== "succeeded") break;
                      }
                    })();
                    onClose();
                  }}
                  className="flex items-baseline justify-between gap-3 rounded-lg px-2 py-1.5 text-left"
                  style={{ color: "var(--ink-dim)" }}
                >
                  <span className="min-w-0 truncate">{d.label}</span>
                  <span className="flex-none text-[11px]" style={{ color: "var(--muted)" }}>
                    {d.hint}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <p className="m-0 px-2 py-1.5 text-[12px]" style={{ color: "var(--muted)" }}>
              没有匹配的目的地。要问系统请用右侧对话栏(⌘K)。
            </p>
          )}

        </div>
      </div>
    </div>
  );
}
