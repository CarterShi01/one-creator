import { deadSources, freshness } from "../attention";
import type { CockpitSnapshot } from "../types";

/**
 * 运营快变量(§2)——muted、更小字号,视觉上明显弱于焦点。
 * 新鲜度(§6:>30min 转 warn)+ 失联源角标 + 意图两态 + 主题切换。
 */
export function SystemStatus({
  snapshot,
  theme,
  offline,
  staleError,
  user,
  loginBypass,
  onLogout,
  onToggleTheme,
}: {
  snapshot: CockpitSnapshot;
  theme: "dark" | "light" | null;
  offline: boolean;
  staleError: string | null;
  user: string | null;
  loginBypass: boolean;
  onLogout: () => void;
  onToggleTheme: () => void;
}) {
  const { stale, label } = freshness(snapshot.generated_at);
  const dead = deadSources(snapshot);
  const submitted = snapshot.intents.filter((i) => i.state === "submitted").length;
  const applied = snapshot.intents.filter((i) => i.state === "applied").length;
  // 拉取失败但手里还有旧快照:显示的是陈数据,必须说清楚,不能让它冒充现状
  const degraded = stale || staleError != null;

  return (
    <div className="flex items-center justify-end gap-2.5 text-[11px]" style={{ color: "var(--muted)" }}>
      {/*
        状态区一律压成**短标签 + tooltip**。原来每项都把话说全("17 小时前 · dumper · 可能已过期"、
        "1 已提交 · 1 已应用"),四五项排开就有六百多像素宽,把左边的焦点主线挤成了"O.."。
        顶栏是常驻区,常驻区里的每个字都在跟主内容抢带宽 —— 细节该躺在 title 里,不该铺在栏上。
      */}
      <span
        className="inline-flex items-center gap-1.5"
        style={{ color: degraded ? "var(--warn)" : "var(--ink-dim)" }}
        title={
          staleError ??
          `${label} · 由 ${snapshot.refreshed_by} 刷新${stale ? " · 可能已过期" : ""}`
        }
      >
        <span
          className="h-[6px] w-[6px] rounded-full"
          style={{ background: degraded ? "var(--warn)" : "var(--ok)" }}
        />
        <span className="mono">{label}</span>
      </span>

      {offline && <span title="VITE_OC_OFFLINE=1:用的是本地 fixture,不是真快照">离线</span>}

      {/* 免登录是个会被忘掉的状态,所以它必须一直在屏幕上。用 warn 色,不混在 muted 里 */}
      {loginBypass && (
        <span
          className="rounded px-1.5"
          style={{ color: "var(--warn)", background: "var(--warn-ghost)" }}
          title="OC_LOGIN_BYPASS=1:登录鉴权已关闭(测试环境专用)。公网部署必须拿掉。"
        >
          免登录
        </span>
      )}

      {dead.length > 0 && (
        <span style={{ color: "var(--warn)" }} title={`失联源:${dead.join(" · ")}`}>
          {dead.length} 源失联
        </span>
      )}

      {submitted + applied > 0 && (
        <span className="mono hidden lg:inline" title={`意图:${submitted} 已提交 · ${applied} 已应用`}>
          意图 {applied}/{submitted + applied}
        </span>
      )}

      <button
        type="button"
        onClick={onToggleTheme}
        aria-label="切换明暗主题"
        className="oc-icon-btn grid flex-none place-items-center"
      >
        {theme === "light" ? "☀" : theme === "dark" ? "☾" : "◐"}
      </button>

      {/* user 为 null = 这台没开登录(本机开发/只 token 守门),那就不该摆一个退不了的退出按钮 */}
      {user && (
        <button type="button" onClick={onLogout} title={`已登录:${user} · 点击退出`} className="oc-btn flex-none">
          退出
        </button>
      )}
    </div>
  );
}
