import { useEffect, useMemo, useState } from "react";
import { MessageCard } from "./MessageCard";
import { bySeverityDesc } from "../attention";
import { useTriage } from "../triage";
import type { MessageGroup, MessageItem } from "../types";

/** 筛选镜(§2)——次级筛选,不是主切分;只过滤,不改排序法则(§7)。 */
const FILTERS: { key: MessageGroup | "all"; label: string }[] = [
  { key: "all", label: "全部" },
  { key: "decision", label: "决策" },
  { key: "digest", label: "早报" },
  { key: "workflow", label: "工作流" },
  { key: "infra", label: "基建" },
  { key: "cost", label: "成本" },
];

/** §7:可见项超过此数时,info + ok 折进 MoreCollapsed。critical/high 永不折。 */
const VISIBLE_THRESHOLD = 12;

/**
 * 消息甲板 = 创始人**每天第一眼**落的地方,所以它的核心动词不是"看",是"消掉"。
 * 分诊(已处理 / 稍后)与键盘流(j/k · e · s · u · Enter)都是为了让一次开机能把甲板扫空;
 * 分诊只是本机阅读状态,不写真相(见 `triage.ts` 的自限三条)。
 */
export function MessageDeck({
  messages,
  keyboard = true,
  onNote,
}: {
  messages: MessageItem[];
  /** 有弹层打开时由 Shell 关掉,避免和输入框抢键。 */
  keyboard?: boolean;
  onNote?: (item: MessageItem) => void;
}) {
  const [filter, setFilter] = useState<MessageGroup | "all">("all");
  const [expanded, setExpanded] = useState(false);
  const [cursor, setCursor] = useState(0);

  const triage = useTriage(messages);

  const filtered = useMemo(
    () => (filter === "all" ? triage.visible : triage.visible.filter((m) => m.group === filter)),
    [triage.visible, filter],
  );
  // 后端已按 severity desc 预排;这里再排一次是防御 —— critical 必须永远置顶。
  const sorted = useMemo(() => bySeverityDesc(filtered), [filtered]);

  const overflowing = sorted.length > VISIBLE_THRESHOLD;
  const shown = overflowing && !expanded ? sorted.filter((m) => m.severity === "critical" || m.severity === "high") : sorted;
  const collapsedCount = sorted.length - shown.length;
  const handledCount = triage.doneCount + triage.snoozedCount;

  // 消掉一条后光标不该跑掉:列表变短时把它夹回最后一条
  useEffect(() => {
    setCursor((c) => Math.max(0, Math.min(c, shown.length - 1)));
  }, [shown.length]);

  useEffect(() => {
    if (!keyboard) return;

    function onKeyDown(e: KeyboardEvent) {
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      const current = shown[cursor];
      switch (e.key) {
        case "j":
        case "ArrowDown":
          e.preventDefault();
          setCursor((c) => Math.min(c + 1, shown.length - 1));
          return;
        case "k":
        case "ArrowUp":
          e.preventDefault();
          setCursor((c) => Math.max(c - 1, 0));
          return;
        case "e":
          if (current) {
            e.preventDefault();
            triage.mark(current.id, "done");
          }
          return;
        case "s":
          if (current) {
            e.preventDefault();
            triage.mark(current.id, "snoozed");
          }
          return;
        case "u":
          if (triage.lastId) {
            e.preventDefault();
            triage.restore(triage.lastId);
          }
          return;
        default:
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [keyboard, shown, cursor, triage]);

  return (
    <section>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h1 className="m-0 text-[18px] leading-tight" style={{ color: "var(--ink)" }}>
          消息 · 现在需要你
        </h1>
        <small style={{ color: "var(--muted)" }}>
          {keyboard ? "j/k 选 · e 已处理 · s 稍后 · u 撤销" : "严重度排序 · 每条指回老家"}
        </small>
      </div>

      <div className="mb-3.5 flex flex-wrap items-center gap-1.5" aria-label="消息筛选">
        {FILTERS.map((f) => {
          const active = filter === f.key;
          return (
            <button
              key={f.key}
              type="button"
              aria-pressed={active}
              onClick={() => {
                setFilter(f.key);
                setExpanded(false);
              }}
              className="h-[30px] rounded-full border px-2.5 text-xs"
              style={{
                borderColor: active ? "var(--accent-dim)" : "var(--line2)",
                background: active ? "var(--accent-ghost)" : "var(--panel)",
                color: active ? "var(--ink)" : "var(--ink-dim)",
              }}
            >
              {f.label}
            </button>
          );
        })}

        {handledCount > 0 && (
          <button
            type="button"
            onClick={triage.restoreAll}
            title="分诊只是本机阅读状态,恢复不影响真相"
            className="ml-auto h-[30px] rounded-full border border-dashed px-2.5 text-xs"
            style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
          >
            本轮已消掉 {triage.doneCount} · 稍后 {triage.snoozedCount} · 全部恢复
          </button>
        )}
      </div>

      {shown.length === 0 && collapsedCount === 0 ? (
        // 空态是好消息,不是错误(§6)
        <p
          className="max-w-[980px] rounded-[10px] border px-3 py-2.5"
          style={{ borderColor: "var(--line)", background: "var(--panel2)", color: "var(--muted)" }}
        >
          {handledCount > 0 ? "甲板已清空 ✓ 本轮处理完了" : "此刻无需你处理 ✓"}
        </p>
      ) : (
        <div className="grid max-w-[980px] gap-2">
          {shown.map((m, i) => (
            <MessageCard
              key={m.id}
              item={m}
              selected={keyboard && i === cursor}
              onDone={() => triage.mark(m.id, "done")}
              onSnooze={() => triage.mark(m.id, "snoozed")}
              onNote={onNote && m.origin?.kind === "project" ? () => onNote(m) : undefined}
            />
          ))}

          {collapsedCount > 0 && (
            <button
              type="button"
              onClick={() => setExpanded(true)}
              className="flex min-h-[42px] items-center justify-between gap-3 rounded-[10px] border border-dashed px-3"
              style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
            >
              <span>还有 {collapsedCount} 条较低优先级</span>
              <span aria-hidden>→</span>
            </button>
          )}
        </div>
      )}
    </section>
  );
}
