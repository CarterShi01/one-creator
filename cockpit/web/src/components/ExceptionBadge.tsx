import { SEVERITY_COLOR, SEVERITY_HINT } from "../severity";
import type { Severity } from "../types";

/**
 * An exception badge: the number is the count needing attention, the color
 * is the highest severity present. Never used to display an inventory
 * count; a caller should not render it at all when the count is zero.
 *
 * Visual weight tiering: all four severities used to share the same
 * solid-fill treatment, so a project badge (critical, red), a team badge
 * (info, cyan), and an infra badge (warn, yellow) all carried identical
 * visual weight. The eye grabs the largest number first, and that number
 * could be entirely info-level backlog — elsewhere in this codebase, info
 * items are explicitly described as things that should be cleaned up, not
 * things blocking right now. The badge that actually blocked something
 * ended up the least noticeable of the three.
 *
 * The point of exception-first was never just reporting an exception, it's
 * making visual weight point the same direction as urgency. So only the
 * two blocking tiers, critical and high, earn a solid fill; info and ok
 * are demoted to an outline — they say "here's some backlog," not "look at
 * me now."
 */

/** The two blocking tiers: solid fill with inverted text, the highest
 visual weight. */
const SOLID: Partial<Record<Severity, { bg: string; fg: string }>> = {
  critical: { bg: "var(--crit)", fg: "#fff" },
  high: { bg: "var(--warn)", fg: "#170f04" },
};

export function ExceptionBadge({
  severity,
  count,
  label,
}: {
  severity: Severity;
  count: number;
  label: string;
}) {
  const solid = SOLID[severity];
  const tone = SEVERITY_COLOR[severity];

  return (
    <span
      aria-label={label}
      title={SEVERITY_HINT[severity]}
      className="mono inline-grid h-5 min-w-[22px] place-items-center rounded-full px-1.5 text-[11px]"
      style={
        solid
          ? { background: solid.bg, color: solid.fg, fontWeight: 700 }
          : // the outline tier: transparent fill with a semantically colored border
// and text — present, but never competing for attention
            {
              background: "transparent",
              color: tone.fg,
              border: `1px solid ${tone.fg}`,
              fontWeight: 500,
              opacity: 0.75,
            }
      }
    >
      {count}
    </span>
  );
}
