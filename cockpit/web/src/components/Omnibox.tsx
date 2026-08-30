/**
 * Omnibox: the trigger for the navigation palette.
 *
 * This shortcut opens deterministic Cockpit navigation. Agent interaction
 * has its own Omnigent Workbench entry and does not share this component.
 *
 * Height is fixed at 32px: the top bar is only 52px tall, and a 40px
 * input would stretch the whole bar into looking like a search page.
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
