import { SEVERITY_COLOR } from "../severity";
import type { Severity } from "../types";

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
