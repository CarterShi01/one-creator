import { useEffect, useRef, useState } from "react";
import type { CockpitSnapshot } from "../../../contract/cockpit.js";
import type { UiActionCall, UiActionResult } from "../../../contract/ui-action.js";
import { buildDestinations, matchDestinations } from "../palette";

/**
 * The navigation palette, summoned on demand.
 *
 * Q&A was split off into a separate, persistent conversation surface. Not
 * an aesthetic choice: navigation and Q&A have entirely different cost
 * structures — navigation is deterministic, instant, and free, while Q&A
 * waits on a model, spends quota, and can be rate limited. Merged into one
 * entry point, a person has to mentally classify their intent before every
 * keypress. The old implementation also cleared its query on every open,
 * correct for navigation (a leftover query would filter the list to
 * nothing) but disastrous for Q&A (the previous answer vanishing on the
 * spot). One component cannot serve two different lifetimes.
 *
 * A Q&A entry point still remains here as a degraded fallback (a narrow
 * screen, or habitually opening this palette before realizing there's a
 * question to ask), but it carries no context awareness and no session —
 * both of those live only in the dedicated conversation surface.
 *
 * The security statement shown to a person here must stay accurate: the
 * answer area's footnote states plainly that it draws only from the
 * snapshot, never memory bodies or credentials. An earlier version of that
 * statement claimed the panel never calls back to the private side at all —
 * no longer true once the panel started fetching live through the tunnel —
 * but "no memory bodies visible" remains true, verified against the actual
 * snapshot shape. A security statement shown to a person should rather be
 * narrower than the truth than wrong.
 *
 * Accessibility: Escape closes it, focus is trapped inside, fully keyboard-reachable.
 */
/** The client-side length cap is a UX convenience only; the server-side
 config is the authority. */
const MAX_QUESTION_CHARS = 500;

export function CommandPalette({
  open,
  onClose,
  snapshot,
  onUiAction,
  onCompose,
}: {
  open: boolean;
  onClose: () => void;
  /** The current snapshot, the source of the destination index —
  projects, goals, roles, infra, all of it. */
  snapshot: CockpitSnapshot;
  /** The exact same executor used by the assistant and evidence links —
  navigation is never given a second path. */
  onUiAction: (call: UiActionCall) => Promise<UiActionResult>;
  /** Opens the intent composer, the one write the public panel is allowed
  to make — a team/memory proposal. */
  onCompose?: () => void;
}) {
  const [q, setQ] = useState("");

  const inputRef = useRef<HTMLInputElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    // every open is a clean slate — a leftover query would filter the
    // navigation list to nothing, looking broken
    setQ("");
    inputRef.current?.focus();
  }, [open]);

  // focus trap: Tab cycles within the palette, never escaping to the
  // cockpit underneath
  useEffect(() => {
    if (!open) return;

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key !== "Tab" || !boxRef.current) return;

      const focusable = boxRef.current.querySelectorAll<HTMLElement>(
        'input, button, a[href], [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable.length) return;

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  // the destination index: channels, every object in the snapshot, and
  // every enumerable filter. Zero model — navigation is deterministic and
  // should never pay for a model round trip or be blocked by quota
  const destinations = buildDestinations(snapshot);
  const matches = matchDestinations(destinations, q);

  return (
    <div
      className="fixed inset-0 grid place-items-start justify-center pt-[78px]"
      style={{ background: "rgba(0,0,0,.42)" }}
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        ref={boxRef}
        role="dialog"
        aria-modal="true"
        aria-label="命令面板"
        className="w-[min(640px,calc(100vw-28px))] overflow-hidden rounded-xl border"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", boxShadow: "0 30px 80px -40px rgba(0,0,0,.8)" }}
      >
        <div className="flex items-center gap-2.5 border-b px-4 py-3" style={{ borderColor: "var(--line)" }}>
          <span
            className="h-[7px] w-[7px] flex-none rounded-full"
            style={{ background: "var(--accent)", boxShadow: "0 0 0 4px var(--accent-ghost)" }}
          />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            maxLength={MAX_QUESTION_CHARS}
            placeholder={`跳到哪里…(${destinations.length} 个目的地;问系统请用右侧对话栏 ⌘K)`}
            aria-label="导航或问系统"
            className="w-full border-0 bg-transparent outline-none"
            style={{ color: "var(--ink)" }}
          />
          <kbd className="mono flex-none rounded-[5px] border px-1.5 py-0.5 text-[11px]" style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}>
            Esc
          </kbd>
        </div>

        <div className="px-4 pt-3 pb-4">
          {onCompose && <div className="mb-3 grid gap-1">
            <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
              动作
            </span>
            <button
              type="button"
              onClick={onCompose}
              className="rounded-lg px-2 py-1.5 text-left"
              style={{ color: "var(--ink-dim)" }}
            >
              记一条到大脑(项目记忆 / 团队)
            </button>
          </div>}

          {matches.length > 0 ? (
            <div className="mb-3 grid gap-1">
              <span className="text-[11px] font-bold uppercase" style={{ color: "var(--muted)" }}>
                {q.trim() ? `匹配 ${matches.length}` : "频道"}
              </span>
              {matches.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => {
                    void (async () => {
                      // run in sequence, stopping at the first failure —
                      // never blame the user for a downstream step's failure
                      for (const call of d.calls) {
                        const result = await onUiAction(call);
                        if (result.state !== "succeeded") break;
                      }
                    })();
                    onClose();
                  }}
                  className="flex items-baseline justify-between gap-3 rounded-lg px-2 py-1.5 text-left"
                  style={{ color: "var(--ink-dim)" }}
                >
                  <span className="min-w-0 truncate">{d.label}</span>
                  <span className="flex-none text-[11px]" style={{ color: "var(--muted)" }}>
                    {d.hint}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <p className="m-0 px-2 py-1.5 text-[12px]" style={{ color: "var(--muted)" }}>
              没有匹配的目的地。要问系统请用右侧对话栏(⌘K)。
            </p>
          )}

        </div>
      </div>
    </div>
  );
}
