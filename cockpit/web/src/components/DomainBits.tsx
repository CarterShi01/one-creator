import type { ReactNode } from "react";
import { SectionHeader } from "../ui";

/** Small pieces shared across the four truth domains: a domain heading,
 a stat block, a nothing-needs-attention notice, and a meta info chip. */

/**
 * A page heading. Just a noun, no subtitle — a subtitle tends to carry
 * design-document phrasing, useful on someone's first day and noise on
 * every day after that. Behavior should be made clear by the interface
 * itself, not by narration.
 *
 * The actions slot is for the right-hand operations area, the standard
 * platform-console layout of a title on the left and actions on the right.
 */
export function DomainHeading({
  title,
  description,
  eyebrow,
  actions,
}: {
  title: string;
  description?: string;
  eyebrow?: string;
  actions?: ReactNode;
  /** Kept for source compatibility while every domain is nested under its page h1. */
  level?: 1 | 2;
}) {
  return <SectionHeader eyebrow={eyebrow} title={title} description={description} actions={actions} />;
}

/**
 * The top stat block, carrying only inventory numbers — project count,
 * total budget, running instances, and the like. These are inventory for
 * drilling into, a different thing from a badge's "how many need you," and
 * must not be conflated.
 *
 * Moved here from a single domain component since another channel needed
 * it too — duplicating it would let the two channels' stat blocks slowly
 * drift apart.
 */
export function Stat({ label, value, note, tone }: { label: string; value: number; note?: string; tone?: boolean }) {
  return (
    <div className="oc-stat">
      <span className="oc-eyebrow">{label}</span>
      <strong className="mono text-[22px] leading-none" style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>
        {value}
      </strong>
      {note && (
        <span className="truncate text-[11px]" style={{ color: "var(--muted)" }} title={note}>
          {note}
        </span>
      )}
    </div>
  );
}

export function EmptyNotice({ text }: { text: string }) {  return (
    <p
      className="m-0 max-w-[980px] rounded-[10px] border px-3 py-2.5"
      style={{ borderColor: "var(--line)", background: "var(--panel2)", color: "var(--muted)" }}
    >
      {text}
    </p>
  );
}

export function Chip({ children }: { children: ReactNode }) {
  return (
    <span className="oc-tag" style={{ borderColor: "var(--line2)", color: "var(--muted)" }}>
      {children}
    </span>
  );
}
