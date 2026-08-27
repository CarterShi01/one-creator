import { Omnibox } from "./Omnibox";
import { SystemStatus } from "./SystemStatus";
import type { Density } from "../density";
import type { Theme } from "../theme";

/** Stable application chrome. Domain data is deliberately loaded by routes. */
export function TopBar({ theme, liveDebug, density, onToggleTheme, onToggleDensity, onOpenPalette }: {
  theme: Theme;
  liveDebug: boolean;
  density: Density;
  onToggleTheme: () => void;
  onToggleDensity: () => void;
  onOpenPalette: () => void;
}) {
  return (
    <header className="oc-topbar">
      <div className="min-w-0" aria-hidden />
      <Omnibox onOpen={onOpenPalette} />
      <div className="oc-top-actions">
        <SystemStatus theme={theme} liveDebug={liveDebug} density={density}
          onToggleTheme={onToggleTheme} onToggleDensity={onToggleDensity} />
      </div>
    </header>
  );
}
