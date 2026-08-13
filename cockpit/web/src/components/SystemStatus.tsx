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
 * 系统状态 —— **一枚可点的芯片**,不是一排不可交互的裸文本。
 *
 * 原来这里并排摆四项:`19 小时前` `离线` `1 源失联` `意图 1/2`。问题不在拥挤,在**失职**:
 * 这是全屏最该被信任的"系统可信度"区,而它报出了异常(1 源失联)却**不给任何路径** ——
 * 哪个源、什么原因、怎么重试,全躺在一个 `title` 里。
 * exception-first 的规矩是"报异常必须同时报出路";只报不给路,人第二次就不再看它。
 *
 * 现在收成一枚芯片:点开 = 逐源健康 + 绝对时间 + 立即重取。
 * 身份(谁登录的 / 免登录 / 退出)已挪去左栏底部 —— 那是慢变量,不该跟新鲜度混排。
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

  // 自己走的时钟:否则"19 小时前"会一直停在页面打开那一刻(见 clock.ts)
  const now = useNow();
  const { stale, label } = freshness(snapshot.generated_at, now);
  const dead = deadSources(snapshot);
  const submitted = snapshot.intents.filter((i) => i.state === "submitted").length;
  const applied = snapshot.intents.filter((i) => i.state === "applied").length;
  const runners = snapshot.runners ?? null;
  const runnerOnline = runners?.filter((node) => node.online).length ?? 0;
  const runnerActive = runners?.reduce((sum, node) => sum + node.active, 0) ?? 0;
  const runnerCapacity = runners?.filter((node) => node.online)
    .reduce((sum, node) => sum + node.capacity, 0) ?? 0;
  const runnerUnhealthy = runners?.filter((node) =>
    !node.online || node.health !== "ok" || node.renew_errors > 0).length ?? 0;
  // 拉取失败但手里还有旧快照:显示的是陈数据,必须说清楚,不能让它冒充现状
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

  // 芯片上只留**一句最坏消息**;其余细节在展开层里。常驻区的每个字都在跟主内容抢带宽。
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

            <span className="oc-eyebrow">Runner</span>
            <dl className="oc-kv">
              <dt>节点</dt>
              <dd className="mono">{runners == null ? "源不可达" : `${runnerOnline}/${runners.length} 在线`}</dd>
              <dt>槽位</dt>
              <dd className="mono">{runners == null ? "—" : `${runnerActive}/${runnerCapacity} 使用中`}</dd>
              {runnerUnhealthy > 0 && (
                <>
                  <dt>异常</dt>
                  <dd style={{ color: "var(--warn)" }}>{runnerUnhealthy} 个节点离线、阻塞或续租异常</dd>
                </>
              )}
            </dl>

            {runners && runners.length > 0 && (
              <ul className="oc-srclist">
                {runners.map((node) => (
                  <li key={node.runner_id}>
                    {node.online && node.health === "ok" && node.renew_errors === 0 ? (
                      <CircleCheck size={13} aria-hidden style={{ color: "var(--ok)" }} className="flex-none" />
                    ) : (
                      <TriangleAlert size={13} aria-hidden style={{ color: "var(--warn)" }} className="flex-none" />
                    )}
                    <span className="mono flex-none">{node.driver || node.runner_id}</span>
                    <span className="truncate" style={{ color: "var(--muted)" }} title={node.last_error || undefined}>
                      {node.active}/{node.capacity} · {node.online ? node.health : "offline"}
                      {node.renew_errors > 0 ? ` · renew×${node.renew_errors}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}

            <div className="oc-popover-sep" />

            {/*
              趋势区。写清楚"本机观测" —— 它不是服务端指标,不能让它冒充系统历史。
              位置放在数据源之上:先回答"在变好还是变坏",再回答"哪个源坏了"。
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
