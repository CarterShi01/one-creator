import { Check, Search, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/**
 * The single implementation of the empty, error, and loading states.
 *
 * These used to be scattered across half a dozen places, each written its
 * own way — some using one class, some inline styles, and each with its
 * own wording. These three states are the most frequently seen surfaces in
 * the product (data hasn't arrived, nothing matched, everything's been
 * handled), and each one looking different meant a person could never
 * build a reflex for recognizing which situation they're in.
 *
 * Each state carries its own tone — this isn't solved by unifying the
 * styling alone: empty is not the same as error (nothing matched means my
 * search was too narrow, everything's handled is good news, and the
 * latter must actually look like a reward); an error must state its cause
 * and a way out, never just a red exclamation mark; and loading must
 * occupy the final layout's actual space, or content arriving later shifts
 * the whole page (layout shift).
 */

type Tone = "neutral" | "good" | "bad";

const TONE_COLOR: Record<Tone, string> = {
  neutral: "var(--muted)",
  good: "var(--ok)",
  bad: "var(--warn)",
};

export function EmptyState({
  title,
  hint,
  tone = "neutral",
  icon,
  action,
}: {
  title: string;
  hint?: string;
  tone?: Tone;
  icon?: LucideIcon;
  action?: ReactNode;
}) {
  const Icon = icon ?? (tone === "good" ? Check : tone === "bad" ? TriangleAlert : Search);
  return (
    <div className="oc-state" role="status">
      <Icon size={16} aria-hidden style={{ color: TONE_COLOR[tone] }} className="mt-[1px] flex-none" />
      <div className="min-w-0">
        <p className="m-0" style={{ color: tone === "neutral" ? "var(--ink-dim)" : TONE_COLOR[tone] }}>
          {title}
        </p>
        {hint && (
          <p className="mt-1 mb-0 text-xs" style={{ color: "var(--muted)" }}>
            {hint}
          </p>
        )}
      </div>
      {action && <div className="ml-auto flex-none">{action}</div>}
    </div>
  );
}

/** A shared, truthful boundary for list-like snapshot sources. */
export function SourceStateNotice({
  source,
  noun,
  emptyHint,
}: {
  source?: { ok: boolean; state?: string; detail?: string };
  noun: string;
  emptyHint?: string;
}) {
  const knownEmpty = source?.ok === true && source.state === "empty";
  return (
    <EmptyState
      tone={knownEmpty ? "neutral" : "bad"}
      title={knownEmpty ? `还没有${noun}` : `${noun}数据暂不可用`}
      hint={knownEmpty
        ? emptyHint ?? "数据源已连接，并确认当前范围为空。"
        : source?.detail ?? "这不是空数据；请在系统状态中检查对应连接后重试。"}
    />
  );
}

/**
 * A list skeleton, occupying the shape of the final layout rather than a
 * spinner. A spinner only says "waiting"; a skeleton also says whether
 * what's coming is a table or a row of cards, so a person doesn't have to
 * reorient their eyes once it arrives.
 */
export function ListSkeleton({ rows = 5, height = 34 }: { rows?: number; height?: number }) {
  return (
    <div className="grid gap-1.5" aria-busy="true" aria-label="加载中">
      {Array.from({ length: rows }, (_, i) => (
        <div
          key={i}
          className="oc-skeleton"
          style={{ height, animationDelay: `${i * 60}ms` }}
        />
      ))}
    </div>
  );
}
