import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { X } from "lucide-react";
import { ToastCtx, type ToastInput, type ToastTone } from "../toast";

/**
 * Toast plus screen reader announcements, the cockpit's only channel for
 * momentary feedback.
 *
 * Why this had to exist: the deck's core verb is dismissal. Pressing the
 * dismiss shortcut used to make a card vanish instantly, with the only
 * hint being a small counter incrementing in the filter bar — a
 * destructive action, zero feedback, and undo hidden behind a keyboard
 * shortcut nobody reads that counter closely enough to notice. Every
 * accidental dismissal became a moment of "where did that just go."
 *
 * Two things happen together, since they're the same event at two
 * resolutions, for the eyes and for the ears: visually, a toast floats in
 * the corner with an in-place undo button, since undo must live exactly
 * where the mistake happened, nowhere else; audibly, a live region
 * announces the same message — the whole site previously had zero live
 * regions, meaning the entire keyboard-driven triage flow was completely
 * silent to a screen reader.
 *
 * Self-imposed limit: a toast only reports something that already
 * happened, carrying no action entry point besides undo. It is not a
 * notification center.
 */

interface ToastRecord extends ToastInput {
  id: number;
  bornAt: number;
}

const TONE_FG: Record<ToastTone, string> = {
  info: "var(--ink)",
  ok: "var(--ok)",
  warn: "var(--warn)",
  crit: "var(--crit)",
};

export function ToastHost({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastRecord[]>([]);
  const seq = useRef(0);

  const push = useCallback((input: ToastInput) => {
    seq.current += 1;
    const rec: ToastRecord = { ...input, id: seq.current, bornAt: Date.now() };
    setItems((prev) => {
      // replacing by the same key keeps one toast active rather than a
      // stack piling up
      const rest = input.key ? prev.filter((t) => t.key !== input.key) : prev;
      // capped at three — beyond that it stops being feedback and starts
      // blocking the view
      return [...rest, rec].slice(-3);
    });
  }, []);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // a single shared 250ms heartbeat reaps expired entries, rather than a
  // timer per toast — the latter would leave orphaned timers firing on
  // ids already replaced by the same-key substitution above
  useEffect(() => {
    if (items.length === 0) return;
    const timer = setInterval(() => {
      const now = Date.now();
      setItems((prev) =>
        prev.filter((t) => now - t.bornAt < (t.timeoutMs ?? (t.action ? 7000 : 3200))),
      );
    }, 250);
    return () => clearInterval(timer);
  }, [items.length]);

  const value = useMemo(() => push, [push]);

  return (
    <ToastCtx.Provider value={value}>
      {children}

      {/* the announcement region is kept separate from the visual one — the
          visual region carries animation and layout, a screen reader only
          needs the sentence. A polite live region never interrupts current
          speech, since triage is a low-risk action and shouldn't cut
          anyone off. */}
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {items.length > 0 ? items[items.length - 1].message : ""}
      </div>

      {/* the visual region does not carry aria-hidden — it contains the
          undo button, and hiding a focusable element is a hard
          accessibility error. It isn't a live region, so a screen reader
          never double-announces it — the announcement is handled entirely
          by the region above. */}
      <div className="oc-toast-host">
        {items.map((t) => (
          <div key={t.id} className="oc-toast">
            <span className="min-w-0 flex-1" style={{ color: TONE_FG[t.tone ?? "info"] }}>
              {t.message}
            </span>
            {t.action && (
              <button
                type="button"
                className="oc-toast-action"
                onClick={() => {
                  t.action?.onAct();
                  dismiss(t.id);
                }}
              >
                {t.action.label}
              </button>
            )}
            <button
              type="button"
              className="oc-toast-close"
              aria-label="关闭提示"
              onClick={() => dismiss(t.id)}
            >
              <X size={12} aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
