import { useEffect, useRef, useState } from "react";
import { CircleCheck, Moon, RefreshCw, Rows2, Rows3, Sun, SunMoon, TriangleAlert } from "lucide-react";
import type { Density } from "../density";
import type { Theme } from "../theme";
import { sourceLabel, sourceStateLabel } from "../source-labels";
import { useSystemQuery } from "../query/experience";

/** A lazy resource query. The application shell itself has no domain-data dependency. */
export function SystemStatus({ theme, liveDebug, density, onToggleTheme, onToggleDensity }: {
  theme: Theme;
  liveDebug: boolean;
  density: Density;
  onToggleTheme: () => void;
  onToggleDensity: () => void;
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const status = useSystemQuery(open);
  const unavailable = Object.values(status.data?.sources ?? {}).filter((source) => !source.ok).length;
  const highlighted = liveDebug || status.isError || unavailable > 0;
  const summary = liveDebug ? "线上" : status.isError ? "状态不可达" : unavailable ? `${unavailable} 项异常` : "系统状态";

  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="oc-system-status flex items-center justify-end gap-2" ref={wrapRef}>
      <div className="relative">
        <button type="button" className="oc-status-chip" aria-expanded={open} aria-haspopup="dialog"
          onClick={() => setOpen((value) => !value)} style={{ color: highlighted ? "var(--warn)" : "var(--ink-dim)" }}>
          <span className="h-[6px] w-[6px] flex-none rounded-full"
            style={{ background: highlighted ? "var(--warn)" : "var(--ok)" }} aria-hidden />
          <span className="mono truncate">{summary}</span>
        </button>
        {open && (
          <div className="oc-popover" role="dialog" aria-label="系统状态">
            <div className="oc-popover-head">
              <span className="oc-eyebrow">实时查询</span>
              <button type="button" className="oc-btn inline-flex items-center gap-1.5"
                onClick={() => void status.refetch()} disabled={status.isFetching}>
                <RefreshCw size={12} aria-hidden />{status.isFetching ? "读取中" : "重新读取"}
              </button>
            </div>
            {status.isPending && <p className="oc-muted">正在读取系统资源…</p>}
            {status.isError && <p style={{ color: "var(--warn)" }}>系统资源暂不可达；其他页面不受影响。</p>}
            {status.data && (
              <>
                <dl className="oc-kv">
                  <dt>观测时间</dt><dd className="mono">{status.data.observed_at}</dd>
                  <dt>Runner</dt><dd className="mono">{status.data.runners == null ? "不可达" : `${status.data.runners.filter((node) => node.online).length}/${status.data.runners.length} 在线`}</dd>
                </dl>
                <div className="oc-popover-sep" />
                <span className="oc-eyebrow">资源状态</span>
                <ul className="oc-srclist">
                  {Object.entries(status.data.sources).map(([name, source]) => (
                    <li key={name}>
                      {source.ok ? <CircleCheck size={13} aria-hidden style={{ color: "var(--ok)" }} className="flex-none" />
                        : <TriangleAlert size={13} aria-hidden style={{ color: "var(--warn)" }} className="flex-none" />}
                      <span className="flex-none">{sourceLabel(name)}</span>
                      <span className="truncate" style={{ color: "var(--muted)" }} title={source.detail}>{sourceStateLabel(source)}</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
      </div>
      <button type="button" onClick={onToggleDensity}
        aria-label={density === "compact" ? "当前紧凑,切到舒适" : "当前舒适,切到紧凑"}
        className="oc-icon-btn grid flex-none place-items-center">
        {density === "compact" ? <Rows3 size={13} aria-hidden /> : <Rows2 size={13} aria-hidden />}
      </button>
      <button type="button" onClick={onToggleTheme} aria-label="切换主题" className="oc-icon-btn grid flex-none place-items-center">
        {theme === "light" ? <Sun size={13} aria-hidden /> : theme === "dark" ? <Moon size={13} aria-hidden /> : <SunMoon size={13} aria-hidden />}
      </button>
    </div>
  );
}
