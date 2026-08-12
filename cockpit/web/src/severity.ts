import type { Severity } from "./types";

/** Maps severity to a semantic color. A semantic color is not an accent
 color and the two are never mixed. */
export const SEVERITY_COLOR: Record<Severity, { fg: string; ghost: string }> = {
  critical: { fg: "var(--crit)", ghost: "var(--crit-ghost)" },
  high: { fg: "var(--warn)", ghost: "var(--warn-ghost)" },
  info: { fg: "var(--accent)", ghost: "var(--accent-ghost)" },
  ok: { fg: "var(--ok)", ghost: "var(--ok-ghost)" },
};

/**
 * Maps severity to plain language.
 *
 * A card used to render the raw enum value directly, leaking an internal
 * enum straight onto the product surface. An enum is for code to read, a
 * label is for a person to read; the two happening to share a name is a
 * coincidence, not a reason to conflate them.
 *
 * The wording is deliberately what-to-do rather than how-severe: what
 * severity actually means in this system is whether it needs you right
 * now, not a disaster scale. "Blocking you / worth a look / for your
 * awareness / resolved" sits closer to the actual question a founder is
 * asking when deciding what to do than a raw severity word does.
 */
export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "拦住你了",
  high: "该看一眼",
  info: "知会",
  ok: "已好",
};

/** A longer explanation for screen readers and tooltips — the label alone
 is too short to carry the why. */
export const SEVERITY_HINT: Record<Severity, string> = {
  critical: "拦住你了:有硬门等你放行,不处理就卡在原地",
  high: "该看一眼:已经出问题,但还没把路堵死",
  info: "知会:该收拾的存量,不急于此刻",
  ok: "已好:仅作确认,无需动作",
};
