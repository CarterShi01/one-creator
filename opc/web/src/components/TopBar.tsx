type Theme = "dark" | "light" | null;

/**
 * 顶栏两节奏(spec §2):左侧焦点=战略慢变量,稳定不闪;右侧新鲜度/意图/主题=运营快变量,muted、更小。
 */
export function TopBar({
  theme,
  onToggleTheme,
}: {
  theme: Theme;
  onToggleTheme: () => void;
}) {
  return (
    <header
      className="grid min-h-[64px] items-center gap-4 border-b px-4"
      style={{
        gridTemplateColumns: "minmax(0,1fr) minmax(220px,380px) auto",
        borderColor: "var(--line)",
        background: "var(--panel2)",
      }}
    >
      <div className="min-w-0 truncate font-semibold" style={{ color: "var(--ink)" }}>
        焦点·战略(慢)—— mainline 占位
      </div>

      <div
        className="flex min-w-0 items-center gap-2 rounded-lg border px-2.5 py-1.5"
        style={{ borderColor: "var(--line2)", background: "var(--bg)", color: "var(--muted)" }}
      >
        <span className="h-1.5 w-1.5 flex-none rounded-full" style={{ background: "var(--accent)" }} />
        <span className="flex-1 truncate">⌘K omnibox</span>
        <kbd className="rounded border px-1.5 text-[11px]" style={{ borderColor: "var(--line2)" }}>
          ⌘K
        </kbd>
      </div>

      <div className="flex items-center gap-3 text-xs" style={{ color: "var(--muted)" }}>
        <span>新鲜度 · 意图 · 主题(占位)</span>
        <button
          type="button"
          onClick={onToggleTheme}
          aria-label="切换明暗主题"
          className="grid h-[30px] w-[30px] place-items-center rounded-lg border"
          style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
        >
          {theme === "light" ? "☀" : "☾"}
        </button>
      </div>
    </header>
  );
}
