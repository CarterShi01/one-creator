import { KIND_LABEL } from "./util";
import type { Severity } from "../../types";

/** 门户共用小件 —— 只有样式没有逻辑,放一处免得四个镜头各写一遍。 */

/** kind 用**中性灰阶**,不用语义色 —— 语义色(红/黄/绿)在座舱里专属严重度,混用会稀释告警。 */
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
  // 脑侧(hermes)与手侧(claude-code/codex)是最常被问的一刀,给它一点 accent 区分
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

/** 复用强度条 —— 让"这本事有多常用"在列表层就能扫出来,不必点进详情。 */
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
  // block 不能省:inline 元素上的宽高会被忽略,点就整个不见了
  return <span className="block h-[7px] w-[7px] flex-none rounded-full" style={{ background: color }} aria-hidden />;
}
