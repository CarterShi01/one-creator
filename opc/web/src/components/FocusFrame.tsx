import type { FocusFrame as FocusFrameData } from "../types";

/**
 * 取景框 · 战略慢变量(§2)——正常 ink、稳定不闪。
 * 主线 + 本周≤3 + 不做;窄屏下 week/notdoing 降级隐藏(§9 M7 的响应式在 CSS 里)。
 */
export function FocusFrame({ focus }: { focus: FocusFrameData }) {
  return (
    <div className="flex min-w-0 items-center gap-4">
      <div className="min-w-[200px] flex-1 basis-auto">
        <span
          className="block text-[11px] font-bold uppercase"
          style={{ color: "var(--muted)" }}
        >
          焦点 · 主线
        </span>
        <strong className="block truncate font-bold" style={{ color: "var(--ink)" }}>
          {focus.mainline}
        </strong>
      </div>

      <div className="hidden min-w-0 shrink flex-nowrap gap-1.5 overflow-hidden xl:flex" aria-label="本周重点">
        {focus.weekly.slice(0, 3).map((item, i) => (
          <span
            key={item}
            className="inline-flex min-w-0 max-w-[180px] shrink items-center gap-1.5 rounded-full border px-2 py-[3px] text-xs"
            style={{ borderColor: "var(--line2)", color: "var(--ink-dim)" }}
            title={item}
          >
            <b className="flex-none" style={{ color: "var(--accent)" }}>
              {i + 1}
            </b>
            <span className="truncate">{item}</span>
          </span>
        ))}
      </div>

      <div className="hidden whitespace-nowrap text-xs 2xl:block" style={{ color: "var(--muted)" }}>
        不做 · {focus.notdoing.join(" · ")}
      </div>
    </div>
  );
}
