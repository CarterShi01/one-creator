import { useId, type ReactNode } from "react";
import type { CardRank } from "@/query";

/**
 * One card of a first screen (resource-experience spec 5.3): name and state,
 * one line that tells the object apart, the activity trace with why it stands
 * here, and at most one mark that needs the person. The whole card opens the
 * object; there are no buttons inside it.
 */
export function ResourceCard({ initial, title, state, summary, rank, onOpen, href, data }: {
  /** One character for the avatar tile. */
  readonly initial: string;
  readonly title: string;
  /** The state chip, e.g. 「进行中」; tone: "attention" for something waiting. */
  readonly state?: { readonly label: string; readonly tone?: "attention" | "muted" | undefined } | undefined;
  readonly summary: string;
  readonly rank?: CardRank | undefined;
  readonly onOpen: () => void;
  /** The object's address, so the card also works as a link (open in a new window). */
  readonly href?: string;
  /** Stable hooks such as `data-project-row`, kept from the list the cards replaced. */
  readonly data?: Readonly<Record<`data-${string}`, string>>;
}) {
  const id = useId();
  const content: ReactNode = <>
    <span className="oc-card__head">
      <span className="oc-card__avatar" aria-hidden>{initial.slice(0, 1).toUpperCase()}</span>
      <span className="oc-card__title" id={`${id}-title`}>{title}</span>
      {/* The same dot and word as the object's page (resource.css .oc-status). */}
      {state ? <span className="oc-status oc-card__state" data-tone={state.tone === "attention" ? "attention" : state.tone === "muted" ? "idle" : "ok"}>{state.label}</span> : null}
    </span>
    <span className="oc-card__summary">{summary}</span>
    {rank ? <span className="oc-card__trace" data-heat={rank.heat} id={`${id}-trace`}>
      <span className="oc-card__trace-line" aria-hidden />
      <span>{rank.reason}</span>
      {rank.mark && rank.mark !== state?.label ? <span className="oc-card__mark">{rank.mark}</span> : null}
    </span> : null}
  </>;
  return href
    ? <a className="oc-card" href={href} {...data} aria-labelledby={`${id}-title`} aria-describedby={rank ? `${id}-trace` : undefined}
      data-heat={rank?.heat} onClick={(event) => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        onOpen();
      }}>{content}</a>
    : <button type="button" className="oc-card" {...data} aria-labelledby={`${id}-title`} aria-describedby={rank ? `${id}-trace` : undefined}
      data-heat={rank?.heat} onClick={onOpen}>{content}</button>;
}
