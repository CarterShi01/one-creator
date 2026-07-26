import type { Severity } from "../types";

const TONE: Record<Severity, { bg: string; fg: string }> = {
  critical: { bg: "var(--crit)", fg: "#fff" },
  high: { bg: "var(--warn)", fg: "#170f04" },
  info: { bg: "var(--accent)", fg: "#06222b" },
  ok: { bg: "var(--ok)", fg: "#06221a" },
};

/**
 * 异常徽标(§7)——数字 = 需你处理的条数,颜色 = 最高严重度。
 * **永远不用它显示库存计数**;count 为 0 时调用方不该渲染它。
 */
export function ExceptionBadge({
  severity,
  count,
  label,
}: {
  severity: Severity;
  count: number;
  label: string;
}) {
  const tone = TONE[severity];
  return (
    <span
      aria-label={label}
      className="mono inline-grid h-5 min-w-[22px] place-items-center rounded-full px-1.5 text-[11px] font-bold"
      style={{ background: tone.bg, color: tone.fg }}
    >
      {count}
    </span>
  );
}
