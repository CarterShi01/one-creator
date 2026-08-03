import type { FocusFrame as FocusFrameData } from "../types";

/**
 * 取景框 —— 主线 + 本周≤3。战略慢变量,稳定不闪。
 *
 * 拿掉了"焦点 · 主线"这个小标题:顶栏最左那行字不需要自我介绍。
 * 层次用**位置 + 字重**表达就够了,再压一行 label 只是把带宽花在解释自己。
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
