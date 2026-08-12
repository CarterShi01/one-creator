import { FocusFrame } from "./FocusFrame";
import { Omnibox } from "./Omnibox";
import { SystemStatus } from "./SystemStatus";
import type { Density } from "../density";
import type { Theme } from "../theme";
import type { TrendPoint } from "../trend";
import type { CockpitSnapshot } from "../types";

/**
 * The top bar carries two different paces: the left side's focus is a
 * strategic, slow-changing variable, stable and never flickering; the
 * right side's freshness/theme are operational, fast-changing, muted and
 * smaller. Height and padding stay in the stylesheet, not scattered
 * across utility classes here.
 *
 * Identity (user, whether login is required, sign out) has moved down to
 * the bottom of the left column — the top bar's corner used to mix "is
 * the data fresh" with "who am I" into one row, two entirely different
 * variables. Creation entry points moved the same way, down into their
 * own pages (a work item is created on the run page, a project on the
 * project page). A global "new" button looks like one entry point for
 * creating anything, but it's actually asking a person to answer "what
 * kind of object" a second time in a dialog, after the page they're
 * already on has answered that question.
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
