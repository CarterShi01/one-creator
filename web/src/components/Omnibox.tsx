/**
 * Omnibox —— 只是 ⌘K palette 的触发器,bot 不常驻。
 * 高度收在 `.oc-omnibox`(32px):顶栏只有 52px,一个 40px 的输入框会把整条栏撑成搜索页。
 */
export function Omnibox({ onOpen }: { onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label="打开命令面板"
      aria-keyshortcuts="Meta+K Control+K"
      className="oc-omnibox"
    >
      <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden className="flex-none">
        <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.5" />
        <path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
      <span className="flex-1 truncate text-left">搜索或提问</span>
      <kbd className="oc-kbd flex-none">⌘K</kbd>
    </button>
  );
}
