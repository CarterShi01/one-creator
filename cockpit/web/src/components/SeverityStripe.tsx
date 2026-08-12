import { SEVERITY_COLOR, SEVERITY_HINT, SEVERITY_LABEL } from "../severity";
import type { Severity } from "../types";

/** The colored stripe on a card's left edge. */
export function SeverityStripe({ severity }: { severity: Severity }) {
  return (
    <span
      aria-hidden
      className="-my-[11px] self-stretch rounded-l"
      style={{ background: SEVERITY_COLOR[severity].fg }}
    />
  );
}

/**
 * A small severity label inside a card, showing plain language, never
 * the raw enum value. A CJK label no longer needs uppercase or
 * extra-bold — those existed to make an all-lowercase English word read
 * as a label, and synthetic bold on CJK glyphs just blurs them together.
 */
export function SeverityTag({ severity }: { severity: Severity }) {
  const c = SEVERITY_COLOR[severity];
  return (
    <span
      className="inline-flex w-fit rounded-[5px] px-1.5 py-0.5 text-[11px] font-semibold"
      style={{ color: c.fg, background: c.ghost }}
      title={SEVERITY_HINT[severity]}
    >
      {SEVERITY_LABEL[severity]}
    </span>
  );
}
