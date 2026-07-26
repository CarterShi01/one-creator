import { useMemo, useState } from "react";
import { MessageCard } from "./MessageCard";
import { bySeverityDesc } from "../attention";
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

export function MessageDeck({ messages }: { messages: MessageItem[] }) {
  const [filter, setFilter] = useState<MessageGroup | "all">("all");
  const [expanded, setExpanded] = useState(false);

  const filtered = useMemo(
    () => (filter === "all" ? messages : messages.filter((m) => m.group === filter)),
    [messages, filter],
  );
  // 后端已按 severity desc 预排;这里再排一次是防御 —— critical 必须永远置顶。
  const sorted = useMemo(() => bySeverityDesc(filtered), [filtered]);

  const overflowing = sorted.length > VISIBLE_THRESHOLD;
  const shown = overflowing && !expanded ? sorted.filter((m) => m.severity === "critical" || m.severity === "high") : sorted;
  const collapsedCount = sorted.length - shown.length;

  return (
    <section>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h1 className="m-0 text-[18px] leading-tight" style={{ color: "var(--ink)" }}>
          消息 · 现在需要你
        </h1>
        <small style={{ color: "var(--muted)" }}>严重度排序 · 每条指回老家</small>
      </div>

      <div className="mb-3.5 flex flex-wrap gap-1.5" aria-label="消息筛选">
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
      </div>

      {shown.length === 0 && collapsedCount === 0 ? (
        // 空态是好消息,不是错误(§6)
        <p
          className="max-w-[980px] rounded-[10px] border px-3 py-2.5"
          style={{ borderColor: "var(--line)", background: "var(--panel2)", color: "var(--muted)" }}
        >
          此刻无需你处理 ✓
        </p>
      ) : (
        <div className="grid max-w-[980px] gap-2">
          {shown.map((m) => (
            <MessageCard key={m.id} item={m} />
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
