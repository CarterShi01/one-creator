import { Fragment, type ReactNode } from "react";

/**
 * Marks the matched text.
 *
 * Why this is necessary: a search box that filters without highlighting
 * leaves a person with "your match is somewhere in these six rows," still
 * having to hunt through each one — especially when the match falls
 * inside a truncated column, where it might not even be visible on
 * screen. Filtering answers "which rows"; highlighting answers "why this
 * row." Doing only the former is only half the job.
 */
export function Highlight({ text, query }: { text: string; query: string }): ReactNode {
  const q = query.trim();
  if (!q || !text) return text;

  // regex metacharacters must be escaped — a search box is user input,
  // and a single unescaped parenthesis could blank the whole table
  const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const parts = text.split(new RegExp(`(${escaped})`, "ig"));
  if (parts.length === 1) return text;

  return (
    <>
      {parts.map((p, i) =>
        p.toLowerCase() === q.toLowerCase() ? (
          <mark key={i} className="oc-mark">
            {p}
          </mark>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        ),
      )}
    </>
  );
}
