import type { ReactNode } from "react";
import { diffStats, lineDiff, type DiffLine } from "./line-diff";

export interface HistoryTimelineItem {
  readonly id: string;
  /** Short label such as "r12 · commit" or "写入". */
  readonly label: string;
  readonly title: ReactNode;
  readonly meta?: ReactNode;
  readonly code?: string;
  readonly current?: boolean;
  readonly actions?: ReactNode;
  /** Expanded content (a diff or a version body). */
  readonly children?: ReactNode;
}

/** One vertical list of versions, shared by Team governance and the space Files history. */
export function HistoryTimeline({ items, label, empty = "还没有版本记录。", footer }: {
  readonly items: readonly HistoryTimelineItem[];
  readonly label: string;
  readonly empty?: string;
  readonly footer?: ReactNode;
}) {
  if (!items.length) return <p className="oc-history-empty">{empty}</p>;
  return <section className="oc-history" aria-label={label}>
    <ol className="oc-history__list">
      {items.map((item) => <li key={item.id} className="oc-history__item" aria-current={item.current ? "true" : undefined}>
        <header><span>{item.label}</span>{item.code ? <code>{item.code}</code> : null}</header>
        <div className="oc-history__title">{item.title}</div>
        {item.meta ? <small>{item.meta}</small> : null}
        {item.actions ? <div className="oc-history__actions">{item.actions}</div> : null}
        {item.children}
      </li>)}
    </ol>
    {footer}
  </section>;
}

function marker(line: DiffLine): string {
  return line.kind === "add" ? "+" : line.kind === "remove" ? "−" : " ";
}

/** A unified line diff; unchanged runs longer than `context * 2` lines are folded. */
export function LineDiffView({ before, after, label, context = 3 }: {
  readonly before: string;
  readonly after: string;
  readonly label: string;
  readonly context?: number;
}) {
  const diff = lineDiff(before, after);
  const stats = diffStats(diff);
  if (!stats.added && !stats.removed) return <p className="oc-history-empty" role="status">两个版本内容相同。</p>;
  const keep = diff.map((line, index) => line.kind !== "same"
    || diff.slice(Math.max(0, index - context), index + context + 1).some((near) => near.kind !== "same"));
  const rows: ReactNode[] = [];
  for (let index = 0; index < diff.length; index += 1) {
    if (!keep[index]) {
      let end = index;
      while (end < diff.length && !keep[end]) end += 1;
      rows.push(<li key={`fold-${index}`} data-kind="fold">… {end - index} 行未变化</li>);
      index = end - 1;
      continue;
    }
    const line = diff[index]!;
    rows.push(<li key={index} data-kind={line.kind}><span aria-hidden>{marker(line)}</span><code>{line.text || " "}</code></li>);
  }
  return <figure className="oc-line-diff" aria-label={label}>
    <figcaption><span>+{stats.added}</span><span>−{stats.removed}</span></figcaption>
    <ol>{rows}</ol>
  </figure>;
}
