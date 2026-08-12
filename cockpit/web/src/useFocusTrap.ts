import { useEffect, useRef } from "react";

/**
 * Focus discipline for an overlay: moves focus in on open, moves it back
 * where it was on close, and traps Tab inside while open.
 *
 * A drawer used to only handle Escape to close: focus stayed on the row
 * that triggered it, so pressing Tab would jump into the table behind the
 * drawer, and a screen reader user had no idea anything new had even
 * appeared on screen. Focus returning to that same row on close is what
 * makes keyboard navigation coherent — without it, every time a drawer
 * closes, focus falls back to the top of the page and a person has to tab
 * through two dozen elements again.
 *
 * Usage: attach the returned ref to the overlay's root element.
 */
export function useFocusTrap<T extends HTMLElement>(
  open: boolean,
  onClose: () => void,
): React.RefObject<T | null> {
  const ref = useRef<T>(null);
  const restoreTo = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;

    restoreTo.current = document.activeElement as HTMLElement | null;

    const node = ref.current;
    // focuses the first interactive element if one exists, otherwise the
    // container itself (requires tabIndex={-1})
    const first = node?.querySelector<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    );
    (first ?? node)?.focus?.();

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key !== "Tab" || !ref.current) return;

      const focusable = Array.from(
        ref.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((el) => el.offsetParent !== null);
      if (focusable.length === 0) return;

      const firstEl = focusable[0];
      const lastEl = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === firstEl) {
        e.preventDefault();
        lastEl.focus();
      } else if (!e.shiftKey && document.activeElement === lastEl) {
        e.preventDefault();
        firstEl.focus();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      // returns focus to where it was — the element may have unmounted
      // during a data refresh, so its presence in the document is checked first
      const target = restoreTo.current;
      if (target && document.contains(target)) target.focus();
    };
  }, [open, onClose]);

  return ref;
}
