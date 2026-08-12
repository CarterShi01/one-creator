import { KIND_LABEL } from "./util";
import type { Severity } from "../../types";

/** Shared portal pieces — styling only, no logic, kept in one place so
 the four lenses don't each rewrite them. */

/** kind uses neutral gray tones, never semantic color — semantic colors
 (red/yellow/green) are reserved for severity in the cockpit, and mixing
 them in would dilute alerts. */
export function KindTag({ kind }: { kind: string }) {
  return (
    <span
      className="mono oc-tag"
      style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
    >
      {KIND_LABEL[kind] ?? kind}
    </span>
  );
}

export function HandTag({ hand }: { hand: string }) {
  // the brain-side versus hand-side split is the most frequently asked
  // question, so it gets a bit of accent color to distinguish it
  const brain = hand === "hermes";
  return (
    <span
      className="mono oc-tag"
      style={{
        borderColor: brain ? "var(--accent-dim)" : "var(--line2)",
        color: brain ? "var(--accent)" : "var(--muted)",
      }}
    >
      {brain ? "◇ " : ""}
      {hand}
    </span>
  );
}

export function Facets<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { key: T; count: number }[];
  value: T | null;
  onChange: (v: T | null) => void;
}) {
  if (options.length <= 1) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="oc-eyebrow">{label}</span>
      <button type="button" className="oc-chip" aria-pressed={value === null} onClick={() => onChange(null)}>
        全部
      </button>
      {options.map((o) => (
        <button
          key={o.key}
          type="button"
          className="oc-chip"
          aria-pressed={value === o.key}
          onClick={() => onChange(value === o.key ? null : o.key)}
        >
          {o.key}
          <span className="mono ml-1 opacity-60">{o.count}</span>
        </button>
      ))}
    </div>
  );
}

/** A reuse-intensity bar, letting "how often is this used" be scanned at
 the list level without opening detail. */
export function ReuseBar({ n, max }: { n: number; max: number }) {
  const pct = max > 0 ? Math.round((n / max) * 100) : 0;
  return (
    <span className="flex items-center gap-1.5">
      <span className="oc-bar" aria-hidden>
        <span
          className="oc-bar-fill"
          style={{ width: `${pct}%`, background: n === 0 ? "var(--warn)" : "var(--accent)" }}
        />
      </span>
      <span className="mono text-[11px]" style={{ color: n === 0 ? "var(--warn)" : "var(--muted)" }}>
        {n}
      </span>
    </span>
  );
}

export function SeverityDot({ severity }: { severity: Severity }) {
  const color =
    severity === "critical" ? "var(--crit)" : severity === "high" ? "var(--warn)" : "var(--accent)";
  // block display can't be omitted — width/height on an inline element
  // are ignored, and the whole dot would just disappear
  return <span className="block h-[7px] w-[7px] flex-none rounded-full" style={{ background: color }} aria-hidden />;
}
