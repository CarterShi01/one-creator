import type { Severity } from "../types";

/** severity → 语义色(§5)。语义色 ≠ accent,不混用。 */
export const SEVERITY_COLOR: Record<Severity, { fg: string; ghost: string }> = {
  critical: { fg: "var(--crit)", ghost: "var(--crit-ghost)" },
  high: { fg: "var(--warn)", ghost: "var(--warn-ghost)" },
  info: { fg: "var(--accent)", ghost: "var(--accent-ghost)" },
  ok: { fg: "var(--ok)", ghost: "var(--ok-ghost)" },
};

/** 卡左侧色条。 */
export function SeverityStripe({ severity }: { severity: Severity }) {
  return (
    <span
      aria-hidden
      className="-my-[11px] self-stretch rounded-l"
      style={{ background: SEVERITY_COLOR[severity].fg }}
    />
  );
}

/** 卡内严重度小标签。 */
export function SeverityTag({ severity }: { severity: Severity }) {
  const c = SEVERITY_COLOR[severity];
  return (
    <span
      className="inline-flex w-fit rounded-[5px] px-1.5 py-0.5 text-[10px] font-extrabold uppercase"
      style={{ color: c.fg, background: c.ghost }}
    >
      {severity}
    </span>
  );
}
