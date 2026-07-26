import { FocusFrame } from "./FocusFrame";
import { Omnibox } from "./Omnibox";
import { SystemStatus } from "./SystemStatus";
import type { CockpitSnapshot } from "../types";

/**
 * 顶栏两节奏:左侧焦点=战略慢变量,稳定不闪;右侧新鲜度/意图/主题=运营快变量,muted、更小。
 * 高度与内边距收在 CSS 的 `.oc-topbar` 里,不在这散落 utility class。
 */
export function TopBar({
  snapshot,
  theme,
  offline,
  staleError,
  user,
  loginBypass,
  onLogout,
  onToggleTheme,
  onOpenPalette,
}: {
  snapshot: CockpitSnapshot;
  theme: "dark" | "light" | null;
  offline: boolean;
  staleError: string | null;
  user: string | null;
  loginBypass: boolean;
  onLogout: () => void;
  onToggleTheme: () => void;
  onOpenPalette: () => void;
}) {
  return (
    <header className="oc-topbar">
      <FocusFrame focus={snapshot.focus} />
      <Omnibox onOpen={onOpenPalette} />
      <SystemStatus
        snapshot={snapshot}
        theme={theme}
        offline={offline}
        staleError={staleError}
        user={user}
        loginBypass={loginBypass}
        onLogout={onLogout}
        onToggleTheme={onToggleTheme}
      />
    </header>
  );
}
