/**
 * Omnibox(§4)——只是 ⌘K palette 的触发器,bot 不常驻。
 * palette 本体在 M5;M2 只保证触发键与视觉到位。
 */
export function Omnibox({ onOpen }: { onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label="打开命令面板"
      aria-keyshortcuts="Meta+K Control+K"
      className="flex min-w-0 items-center gap-2.5 rounded-lg border px-2.5 py-2 text-left"
      style={{ borderColor: "var(--line2)", background: "var(--bg)", color: "var(--muted)" }}
    >
      <span
        className="h-[7px] w-[7px] flex-none rounded-full"
        style={{ background: "var(--accent)", boxShadow: "0 0 0 4px var(--accent-ghost)" }}
      />
      <span className="flex-1 truncate">问系统 · 导航到哪里...</span>
      <kbd
        className="mono flex-none rounded-[5px] border px-1.5 py-0.5 text-[11px]"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
      >
        ⌘K
      </kbd>
    </button>
  );
}
