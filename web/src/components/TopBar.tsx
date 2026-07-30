import { FocusFrame } from "./FocusFrame";
import { Omnibox } from "./Omnibox";
import { SystemStatus } from "./SystemStatus";
import type { Density } from "../density";
import type { Theme } from "../theme";
import type { TrendPoint } from "../trend";
import type { CockpitSnapshot } from "../types";

/**
 * 顶栏两节奏:左侧焦点=战略慢变量,稳定不闪;右侧新鲜度/主题=运营快变量,muted、更小。
 * 高度与内边距收在 CSS 的 `.oc-topbar` 里,不在这散落 utility class。
 *
 * 身份(user / 免登录 / 退出)已下沉到左栏底部 —— 顶栏右上角原来把
 * "数据新不新"和"我是谁"混成一排,这是两种完全不同的变量。
 * 创建入口同理下沉到各自的页面(运行页建工作项、项目页建项目)。
 * 全局 `+新建` 看上去是"一个入口就能建所有东西",实际上只是把"建哪类对象"
 * 这个已经被页面回答过的问题,又在弹窗里问了人一遍。
 */
export function TopBar({
  snapshot,
  theme,
  offline,
  liveDebug,
  staleError,
  density,
  trend,
  onToggleTheme,
  onToggleDensity,
  onOpenPalette,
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
  onOpenPalette: () => void;
  onReload: () => void;
}) {
  return (
    <header className="oc-topbar">
      <FocusFrame focus={snapshot.focus} />
      <Omnibox onOpen={onOpenPalette} />
      <div className="oc-top-actions">
        <SystemStatus
          snapshot={snapshot}
          theme={theme}
          offline={offline}
          liveDebug={liveDebug}
          staleError={staleError}
          density={density}
          trend={trend}
          onToggleTheme={onToggleTheme}
          onToggleDensity={onToggleDensity}
          onReload={onReload}
        />
      </div>
    </header>
  );
}
