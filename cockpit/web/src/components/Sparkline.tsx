import { Minus, TrendingDown, TrendingUp } from "lucide-react";
import { delta, type TrendKey, type TrendPoint } from "../trend";

/**
 * 迷你趋势 —— 一条 svg 折线 + 一个与上次的差。
 *
 * 刻意做得极小(56×16):它是**给数字加一个方向**,不是一张图表。
 * 一旦长成图表,人就会开始盯着它读细节,而这些数只有"在涨还是在落"是有决策价值的。
 *
 * 语义色反着用:`异常数在涨` = 坏(warn),`在落` = 好(ok)。
 * 所以 `invert` 默认为 true —— 这些指标全是"越少越好"。
 */
export function Sparkline({
  points,
  metric,
  label,
}: {
  points: TrendPoint[];
  metric: TrendKey;
  label: string;
}) {
  if (points.length < 2) {
    return (
      <span className="oc-spark-empty" title="本机还只观测到一份快照,攒够两份才有趋势">
        —
      </span>
    );
  }

  const values = points.map((p) => p[metric]);
  const max = Math.max(1, ...values);
  const w = 56;
  const h = 16;
  const step = w / Math.max(1, values.length - 1);
  const d = values
    .map((v, i) => `${i === 0 ? "M" : "L"}${(i * step).toFixed(1)},${(h - (v / max) * (h - 2) - 1).toFixed(1)}`)
    .join(" ");

  const dv = delta(points, metric) ?? 0;
  const tone = dv > 0 ? "var(--warn)" : dv < 0 ? "var(--ok)" : "var(--muted)";
  const Icon = dv > 0 ? TrendingUp : dv < 0 ? TrendingDown : Minus;

  return (
    <span
      className="oc-spark"
      title={`${label}:本机观测到的最近 ${values.length} 份快照;较上次 ${dv > 0 ? "+" : ""}${dv}`}
    >
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden focusable="false">
        <path d={d} fill="none" stroke={tone} strokeWidth="1.25" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <span className="mono inline-flex items-center gap-0.5" style={{ color: tone }}>
        <Icon size={10} aria-hidden />
        {dv > 0 ? `+${dv}` : dv}
      </span>
    </span>
  );
}
