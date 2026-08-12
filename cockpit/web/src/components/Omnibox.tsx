/**
 * Omnibox: the trigger for the navigation palette.
 *
 * The shortcut changed away from an earlier binding once that key was
 * given to a persistent conversation surface. Division of labor: one key
 * places the cursor in that conversation surface (asking the system),
 * this shortcut opens the navigation palette (jumping to a channel). The
 * two have entirely different cost structures — navigation is
 * deterministic, instant, and free, while asking a question waits on a
 * model and spends quota. Merged into one entry point, a person has to
 * mentally classify their intent before every keypress.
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
