import type { FocusFrame as FocusFrameData } from "../types";

/**
 * The focus frame: the main thread plus at most three items for the
 * week. A strategic, slow-changing variable, stable and never flickering.
 *
 * A small heading was removed — the top bar's leftmost text doesn't need
 * to introduce itself. Position and weight alone carry the hierarchy;
 * adding a label just spends bandwidth explaining itself.
 */
export function FocusFrame({ focus }: { focus: FocusFrameData }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <strong className="oc-focus-main truncate" title={focus.mainline}>
        {focus.mainline}
      </strong>

      <div
        className="hidden min-w-0 shrink flex-nowrap items-center gap-1.5 overflow-hidden xl:flex"
        aria-label="本周重点"
      >
        {focus.weekly.slice(0, 3).map((item) => (
          <span key={item} className="oc-focus-chip truncate" title={item}>
            {item}
          </span>
        ))}
      </div>
    </div>
  );
}
