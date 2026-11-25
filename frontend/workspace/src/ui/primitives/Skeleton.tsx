import "./skeleton.css";

export type SkeletonVariant = "rows" | "cards" | "page" | "lines" | "board";

const SHAPES: Readonly<Record<Exclude<SkeletonVariant, "page">, string>> = {
  rows: "row", cards: "card", lines: "line", board: "column",
};

/**
 * The shape of content that is on its way, for a first read with nothing to
 * show yet. Only the no-data state uses it: a page with earlier data shows
 * that data. Screen readers hear `label`; the blocks themselves are hidden.
 */
export function Skeleton({ label, variant = "rows", rows = 4, className }: {
  readonly label: string;
  readonly variant?: SkeletonVariant;
  readonly rows?: number;
  readonly className?: string;
}) {
  const count = Math.max(1, Math.min(Math.round(rows), 12));
  const blocks = variant === "page"
    ? ["title", "line", "line-short", "block", "line", "line-short"].map((shape, index) => <i key={index} data-shape={shape} />)
    : Array.from({ length: count }, (_, index) => <i key={index} data-shape={SHAPES[variant]} data-short={index % 3 === 2 || undefined} />);
  return <div className={className ? `oc-skeleton ${className}` : "oc-skeleton"} data-variant={variant} role="status" aria-busy="true">
    <span className="oc-visually-hidden">{label}</span>
    <div className="oc-skeleton__blocks" aria-hidden="true">{blocks}</div>
  </div>;
}

/** One short placeholder inside a line of text, such as a value in a facts list. */
export function SkeletonText({ label, width = "6em" }: { readonly label: string; readonly width?: string }) {
  return <span className="oc-skeleton-text" role="status" aria-busy="true" style={{ width }}>
    <span className="oc-visually-hidden">{label}</span>
  </span>;
}
