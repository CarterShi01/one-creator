/**
 * Omnibox —— **导航 palette 的触发器**(⌘P)。
 *
 * ★ 2026-07-27:快捷键从 ⌘K 换成 ⌘P,因为 ⌘K 给了常驻对话栏(`ChatRail.tsx`)。
 *   分工:⌘K 把光标放进对话栏(问系统)· ⌘P 打开这个(跳到某个频道)。
 *   两件事的代价结构不同 —— 导航确定性、即时、不花钱;问答要等模型、要计配额。
 *   合在一个入口里,人每次按下去前都得先在心里分一次类。
 *
 * 高度收在 `.oc-omnibox`(32px):顶栏只有 52px,一个 40px 的输入框会把整条栏撑成搜索页。
 */
export function Omnibox({ onOpen }: { onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label="打开导航面板"
      aria-keyshortcuts="Meta+P Control+P"
      className="oc-omnibox"
    >
      <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden className="flex-none">
        <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.5" />
        <path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
      <span className="flex-1 truncate text-left">跳到…</span>
      <kbd className="oc-kbd flex-none">⌘P</kbd>
    </button>
  );
}
