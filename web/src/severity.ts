import type { Severity } from "./types";

/** severity → 语义色(§5)。语义色 ≠ accent,不混用。 */
export const SEVERITY_COLOR: Record<Severity, { fg: string; ghost: string }> = {
  critical: { fg: "var(--crit)", ghost: "var(--crit-ghost)" },
  high: { fg: "var(--warn)", ghost: "var(--warn-ghost)" },
  info: { fg: "var(--accent)", ghost: "var(--accent-ghost)" },
  ok: { fg: "var(--ok)", ghost: "var(--ok-ghost)" },
};
