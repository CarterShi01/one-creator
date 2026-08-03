import { SEVERITY_COLOR, SEVERITY_HINT } from "../severity";
import type { Severity } from "../types";

/**
 * 异常徽标(§7)——数字 = 需你处理的条数,颜色 = 最高严重度。
 * **永远不用它显示库存计数**;count 为 0 时调用方不该渲染它。
 *
 * ── 权重分级(P0-5)────────────────────────────────────────────────────────
 * 原来四档一律"实心底 + 反白字",于是左栏上 `项目 2`(critical 红)、`团队 7`(info 青)、
 * `基建 1`(warn 黄)三个徽标**视觉重量完全相同**。眼睛先抓最大的数字 `7`,
 * 而那 7 条全是 info —— attention.ts 自己都写着"它们是该收拾的存量,不是现在拦着你的事"。
 * 真正拦路的那个 `2` 反而最不显眼。
 *
 * exception-first 的关键从来不是"把异常报出来",是**让重量与紧迫度同向**。
 * 所以只有会拦路的两档(critical / high)配得上实心;info / ok 降为描边 —— 它们说
 * "有这么些存量",不说"现在看我"。
 */

/** 拦路的两档:实心底 + 反白字,最高视觉重量。 */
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
          : // 描边档:透明底 + 语义色边框与文字。它在场,但不抢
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
