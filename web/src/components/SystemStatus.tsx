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
    <div className="flex items-center justify-end gap-3 text-xs" style={{ color: "var(--muted)" }}>
      <span
        className="inline-flex items-center gap-1.5"
        style={{ color: degraded ? "var(--warn)" : "var(--ink-dim)" }}
        title={staleError ?? (stale ? "快照可能已过期" : undefined)}
      >
        <span
          className="h-[7px] w-[7px] rounded-full"
          style={{ background: degraded ? "var(--warn)" : "var(--ok)" }}
        />
        <span className="mono">
          {label} · {snapshot.refreshed_by}
          {staleError ? " · 刷新失败" : stale ? " · 可能已过期" : ""}
        </span>
      </span>

      {offline && <span title="VITE_OC_OFFLINE=1:用的是本地 fixture,不是真快照">离线样本</span>}

      {/* 免登录是个会被忘掉的状态,所以它必须一直在屏幕上。用 warn 色,不混在 muted 里 */}
      {loginBypass && (
        <span
          className="rounded border px-1.5"
          style={{ color: "var(--warn)", borderColor: "var(--warn)", background: "var(--warn-ghost)" }}
          title="OC_LOGIN_BYPASS=1:登录鉴权已关闭(测试环境专用)。公网部署必须拿掉。"
        >
          免登录
        </span>
      )}

      {dead.length > 0 && <span title={dead.join(" · ")}>{dead.length} 源失联</span>}

      <span className="hidden md:inline">
        意图 <b style={{ color: "var(--ink-dim)" }}>{submitted} 已提交</b> ·{" "}
        <b style={{ color: "var(--ink-dim)" }}>{applied} 已应用</b>
      </span>

      <button
        type="button"
        onClick={onToggleTheme}
        aria-label="切换明暗主题"
        className="grid h-[30px] w-[30px] flex-none place-items-center rounded-lg border"
        style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
      >
        {theme === "light" ? "☀" : theme === "dark" ? "☾" : "◐"}
      </button>

      {/* user 为 null = 这台没开登录(本机开发/只 token 守门),那就不该摆一个退不了的退出按钮 */}
      {user && (
        <button
          type="button"
          onClick={onLogout}
          title={`已登录:${user} · 点击退出`}
          className="min-h-[30px] flex-none rounded-lg border px-2"
          style={{ borderColor: "var(--line2)", background: "var(--panel)", color: "var(--ink-dim)" }}
        >
          退出
        </button>
      )}
    </div>
  );
}
