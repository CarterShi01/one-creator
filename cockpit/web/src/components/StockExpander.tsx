import { useState, type ReactNode } from "react";

/**
 * Inventory collapse: by default only what needs attention shows,
 * inventory is always one interaction away. The count appears only in
 * this expand button's own label, never spread across the first screen.
 */
export function StockExpander({
  label,
  count,
  children,
}: {
  label: string;
  count: number;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);

  if (count <= 0) return null;

  return (
    <div className="max-w-[980px]">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex min-h-[42px] w-full items-center justify-between gap-3 rounded-[10px] border border-dashed px-3"
        style={{ borderColor: "var(--line2)", color: "var(--muted)" }}
      >
        <span>
          {label}({count})
        </span>
        <span aria-hidden>{open ? "↑" : "→"}</span>
      </button>
      {open && <div className="mt-2">{children}</div>}
    </div>
  );
}
