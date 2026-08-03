import { SEVERITY_COLOR, SEVERITY_HINT, SEVERITY_LABEL } from "../severity";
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

/**
 * 卡内严重度小标签 —— 显示**人话**,不显示枚举值。
 * 中文标签不再需要 uppercase / extrabold:那两条是为了让全小写英文单词看起来像标签,
 * 中文字体里的合成加粗只会让它糊成一坨。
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
