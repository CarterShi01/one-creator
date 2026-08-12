import { useEffect, useRef, useState } from "react";
import { CircleCheck, Moon, RefreshCw, Rows2, Rows3, Sun, SunMoon, TriangleAlert, WifiOff } from "lucide-react";
import { Sparkline } from "./Sparkline";
import { deadSources, freshness } from "../attention";
import { absoluteTime, useNow } from "../clock";
import type { Density } from "../density";
import type { Theme } from "../theme";
import type { TrendPoint } from "../trend";
import type { CockpitSnapshot } from "../types";

/**
 * System status: one clickable chip, not a row of non-interactive bare text.
 *
 * This used to be four items laid side by side. The problem wasn't
 * crowding, it was a failure of duty: this is the single most-trusted
 * "is the system trustworthy" area on the whole screen, and it reported an
 * anomaly with no path forward at all — which source, why, how to retry,
 * all buried in a tooltip. Exception-first's own rule is that reporting an
 * exception must come with a way out; reporting without a way out means a
 * person stops looking at it after the second time.
 *
 * Now it's one chip: opening it reveals per-source health, an absolute
 * timestamp, and an immediate refetch. Identity (who's logged in, whether
 * login is required, sign out) has moved to the bottom of the left column
 * — a slow variable that shouldn't be mixed in with freshness.
 */
export function SystemStatus({
  snapshot,
  theme,
  offline,
  liveDebug,
  staleError,
  density,
  trend,
  onToggleTheme,
  onToggleDensity,
  onReload,
}: {
  snapshot: CockpitSnapshot;
  theme: Theme;
  offline: boolean;
  liveDebug: boolean;
  staleError: string | null;
  density: Density;
  trend: TrendPoint[];
  onToggleTheme: () => void;
  onToggleDensity: () => void;
  onReload: () => void;
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  // runs its own clock, or a relative timestamp would freeze at the
  // moment the page was opened
  const now = useNow();
  const { stale, label } = freshness(snapshot.generated_at, now);
  const dead = deadSources(snapshot);
  const submitted = snapshot.intents.filter((i) => i.state === "submitted").length;
  const applied = snapshot.intents.filter((i) => i.state === "applied").length;
  // a failed fetch with an old snapshot still in hand must state plainly
  // that what's shown is stale, never letting it pass as current
  const degraded = stale || staleError != null || dead.length > 0;

  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (!wrapRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  // the chip itself carries only the single worst message; every other
  // detail lives in the expanded layer — every character in a standing
  // area competes with the main content for attention
  const snapshotSummary = dead.length > 0 ? `${dead.length} 源失联` : staleError ? "拉取失败" : label;
  const summary = liveDebug ? `线上 · ${snapshotSummary}` : snapshotSummary;
  const highlighted = degraded || liveDebug;

  return (
    <div className="oc-system-status flex items-center justify-end gap-2" ref={wrapRef}>
      <div className="relative">
        <button
          type="button"
          className="oc-status-chip"
          aria-expanded={open}
          aria-haspopup="dialog"
          onClick={() => setOpen((v) => !v)}
          style={{ color: highlighted ? "var(--warn)" : "var(--ink-dim)" }}
        >
          <span
            className="h-[6px] w-[6px] flex-none rounded-full"
            style={{ background: highlighted ? "var(--warn)" : "var(--ok)" }}
            aria-hidden
          />
          <span className="mono truncate">{summary}</span>
          {offline && <WifiOff size={12} aria-hidden className="flex-none" />}
        </button>

        {open && (
          <div className="oc-popover" role="dialog" aria-label="系统状态">
            <div className="oc-popover-head">
              <span className="oc-eyebrow">快照</span>
              <button
                type="button"
                className="oc-btn inline-flex items-center gap-1.5"
                onClick={() => {
                  onReload();
                  setOpen(false);
                }}
              >
                <RefreshCw size={12} aria-hidden />
                立即重取
              </button>
            </div>

            <dl className="oc-kv">
              <dt>生成于</dt>
              <dd className="mono">
                {label} · {absoluteTime(snapshot.generated_at)}
              </dd>
              <dt>刷新者</dt>
              <dd>{snapshot.refreshed_by === "dumper" ? "dumper(定时)" : "手动"}</dd>
              {stale && (
                <>
                  <dt>过期</dt>
                  <dd style={{ color: "var(--warn)" }}>超过 30 分钟未刷新,下面的数字可能是陈的</dd>
                </>
              )}
              {staleError && (
                <>
                  <dt>上次拉取</dt>
                  <dd style={{ color: "var(--warn)" }}>{staleError}</dd>
                </>
              )}
              {offline && (
                <>
                  <dt>离线</dt>
                  <dd>VITE_OC_OFFLINE=1:用的是本地 fixture,不是真快照</dd>
                </>
              )}
              {liveDebug && (
                <>
                  <dt>线上联调</dt>
                  <dd style={{ color: "var(--warn)" }}>经公网 Gateway 读取线上 Brain;写操作会真实生效</dd>
                </>
              )}
              {submitted + applied > 0 && (
                <>
                  <dt>意图</dt>
                  <dd className="mono">
                    {applied} 已应用 · {submitted} 已提交
                  </dd>
                </>
              )}
            </dl>

            <div className="oc-popover-sep" />

            {/*
              the trend section states plainly that this is a local
              observation, never letting it pass as a server-side metric or
              system history. Placed above the data sources: answer "is it
              getting better or worse" before "which source is broken."
            */}
            <div className="flex items-center justify-between gap-2">
              <span className="oc-eyebrow">趋势</span>
              <span className="text-[10px]" style={{ color: "var(--muted)" }}>
                本机观测到的最近 {trend.length} 份快照
              </span>
            </div>
            <dl className="oc-kv">
              <dt>需你处理</dt>
              <dd>
                <Sparkline points={trend} metric="messages" label="甲板条数" />
              </dd>
              <dt>基建异常</dt>
              <dd>
                <Sparkline points={trend} metric="infra" label="基建异常数" />
              </dd>
              <dt>源失联</dt>
              <dd>
                <Sparkline points={trend} metric="dead" label="失联源数" />
              </dd>
            </dl>

            <div className="oc-popover-sep" />

            <span className="oc-eyebrow">数据源</span>
            <ul className="oc-srclist">
              {Object.entries(snapshot.sources).map(([name, s]) => (
                <li key={name}>
                  {s.ok ? (
                    <CircleCheck size={13} aria-hidden style={{ color: "var(--ok)" }} className="flex-none" />
                  ) : (
                    <TriangleAlert size={13} aria-hidden style={{ color: "var(--warn)" }} className="flex-none" />
                  )}
                  <span className="mono flex-none">{name}</span>
                  <span className="truncate" style={{ color: "var(--muted)" }} title={s.detail}>
                    {s.ok ? "正常" : (s.detail ?? "失联,原因未回报")}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <button
        type="button"
        onClick={onToggleDensity}
        aria-label={density === "compact" ? "当前紧凑,切到舒适" : "当前舒适,切到紧凑"}
        title={density === "compact" ? "紧凑 · 点击换回舒适" : "舒适 · 点击换成紧凑"}
        className="oc-icon-btn grid flex-none place-items-center"
      >
        {density === "compact" ? <Rows3 size={13} aria-hidden /> : <Rows2 size={13} aria-hidden />}
      </button>

      <button
        type="button"
        onClick={onToggleTheme}
        aria-label={
          theme === "light"
            ? "当前浅色,切到深色"
            : theme === "dark"
              ? "当前深色,切到浅色"
              : "当前跟随系统,点击切换"
        }
        title={theme === null ? "跟随系统" : theme === "light" ? "浅色" : "深色"}
        className="oc-icon-btn grid flex-none place-items-center"
      >
        {theme === "light" ? (
          <Sun size={13} aria-hidden />
        ) : theme === "dark" ? (
          <Moon size={13} aria-hidden />
        ) : (
          <SunMoon size={13} aria-hidden />
        )}
      </button>
    </div>
  );
}
