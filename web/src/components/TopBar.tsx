import { Plus } from "lucide-react";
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
  onCreate,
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
  onCreate?: () => void;
  onReload: () => void;
}) {
  return (
    <header className="oc-topbar">
      <FocusFrame focus={snapshot.focus} />
      <Omnibox onOpen={onOpenPalette} />
      <div className="oc-top-actions">
        {onCreate && (
          <button type="button" className="action-primary oc-create-trigger" onClick={onCreate} aria-label="新建工作项或项目">
            <Plus size={15} aria-hidden />
            <span>新建</span>
          </button>
        )}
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
