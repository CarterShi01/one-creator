import { useState, type ReactNode } from "react";

/**
 * 存量折叠(§7)——默认只显示需要你关注的,库存一律藏在**一次交互之外**。
 * 计数只出现在这个展开按钮的标签里(§7 明示的写法:"全部项目(N)→"),不铺在首屏。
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
