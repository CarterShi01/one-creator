import { Minus, TrendingDown, TrendingUp } from "lucide-react";
import { delta, type TrendKey, type TrendPoint } from "../trend";

/**
 * A tiny trend indicator: an SVG line plus a delta from the previous
 * value.
 *
 * Deliberately kept minuscule: it's meant to give a number a direction,
 * not to be a chart. Grown into a chart, people start reading it for
 * detail, while the only thing with decision value here is whether it's
 * rising or falling.
 *
 * Semantic color is inverted: a rising exception count is bad (warn), a
 * falling one is good (ok). So invert defaults to true — these metrics
 * are all "less is better."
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
