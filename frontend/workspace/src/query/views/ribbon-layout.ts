/**
 * How the action ribbon fits its width (resource-experience spec 9.3, 9.10).
 *
 * The ribbon is three rows tall and never scrolls sideways. Its height stays
 * fixed; when the window narrows it gives up width in this order, each step
 * only when the previous one was not enough:
 *
 *   1. the view area's filters fold into one 筛选 button, the scope gets slim;
 *   2. from the rightmost group, the last actions move into that group's 更多
 *      (a group always keeps its first column);
 *   3. from the rightmost group, large actions become small;
 *   4. direct operations show their icon only;
 *   5. Review and Organize collapse into one button each (the full group in a flyout);
 *   6. Agent actions show their icon only;
 *   7. Use, then New, collapse too.
 *
 * Afterwards, anything folded in step 2 comes back while it still fits.
 *
 * This is a pure function of measured widths, so a narrow window is planned
 * in one pass (no measure–shrink–measure loop) and the plan is testable.
 */

export interface RibbonItemSize {
  readonly ref: string;
  readonly kind: "agent" | "direct";
  readonly prominent: boolean;
  /** Width drawn large: icon above, name below. */
  readonly big: number;
  /** Width drawn small: icon and name on one row. */
  readonly small: number;
  /** Width of the small form with its name hidden. */
  readonly icon: number;
}

export interface RibbonGroupSize {
  readonly key: string;
  /** Narrowest the group may be: its caption and the 更多 arrow. */
  readonly caption: number;
  /** In catalog order (`order`, then title). */
  readonly items: readonly RibbonItemSize[];
}

export interface RibbonMeasure {
  readonly scope: { readonly full: number; readonly slim: number };
  readonly view: { readonly full: number; readonly collapsed: number };
  readonly groups: readonly RibbonGroupSize[];
  /** A whole group drawn as one button. */
  readonly collapsedGroup: number;
  /** Horizontal padding plus the dividing line of one group. */
  readonly groupChrome: number;
  /** Space between two columns of a group. */
  readonly gap: number;
}

export type RibbonColumn =
  | { readonly kind: "big"; readonly ref: string }
  | { readonly kind: "small"; readonly refs: readonly string[] };

export interface RibbonGroupPlan {
  readonly key: string;
  readonly collapsed: boolean;
  /** Large actions are drawn small. */
  readonly shrunk: boolean;
  readonly columns: readonly RibbonColumn[];
  /** Refs moved into the group's 更多, in display order. */
  readonly folded: readonly string[];
  readonly width: number;
}

export interface RibbonPlan {
  readonly slim: boolean;
  readonly viewCollapsed: boolean;
  readonly directIcons: boolean;
  readonly agentIcons: boolean;
  readonly groups: readonly RibbonGroupPlan[];
  readonly width: number;
  readonly fits: boolean;
}

interface State {
  slim: boolean;
  viewCollapsed: boolean;
  directIcons: boolean;
  agentIcons: boolean;
  fold: Map<string, number>;
  shrunk: Set<string>;
  collapsed: Set<string>;
}

/** Large actions first (catalog order), then the small ones (catalog order). */
export function displayOrder(items: readonly RibbonItemSize[]): readonly RibbonItemSize[] {
  return [...items.filter((item) => item.prominent), ...items.filter((item) => !item.prominent)];
}

function columnsOf(items: readonly RibbonItemSize[], shrunk: boolean): RibbonColumn[] {
  const columns: RibbonColumn[] = [];
  let smalls: string[] = [];
  for (const item of items) {
    if (item.prominent && !shrunk) { columns.push({ kind: "big", ref: item.ref }); continue; }
    smalls.push(item.ref);
    if (smalls.length === 3) { columns.push({ kind: "small", refs: smalls }); smalls = []; }
  }
  if (smalls.length) columns.push({ kind: "small", refs: smalls });
  return columns;
}

/** How many leading items make up a group's first column: it never folds away. */
function firstColumnCount(items: readonly RibbonItemSize[], shrunk: boolean): number {
  const ordered = displayOrder(items);
  const first = ordered[0];
  if (!first) return 0;
  if (first.prominent && !shrunk) return 1;
  return Math.min(3, ordered.filter((item) => !item.prominent || shrunk).length);
}

function groupPlan(group: RibbonGroupSize, state: State, measure: RibbonMeasure): RibbonGroupPlan {
  if (state.collapsed.has(group.key)) {
    return { key: group.key, collapsed: true, shrunk: false, columns: [], folded: group.items.map((item) => item.ref), width: measure.collapsedGroup };
  }
  const shrunk = state.shrunk.has(group.key);
  const ordered = displayOrder(group.items);
  const fold = Math.min(state.fold.get(group.key) ?? 0, ordered.length);
  const shown = ordered.slice(0, ordered.length - fold);
  const folded = ordered.slice(ordered.length - fold).map((item) => item.ref);
  const byRef = new Map(group.items.map((item) => [item.ref, item] as const));
  const columns = columnsOf(shown, shrunk);
  const widthOf = (item: RibbonItemSize, big: boolean): number => {
    if (big) return item.big;
    const iconOnly = item.kind === "direct" ? state.directIcons : state.agentIcons;
    return iconOnly ? item.icon : item.small;
  };
  const content = columns.reduce((sum, column) => sum + (column.kind === "big"
    ? widthOf(byRef.get(column.ref)!, true)
    : Math.max(...column.refs.map((ref) => widthOf(byRef.get(ref)!, false)))), 0)
    + Math.max(0, columns.length - 1) * measure.gap;
  return { key: group.key, collapsed: false, shrunk, columns, folded, width: Math.max(group.caption, content + measure.groupChrome) };
}

function evaluate(state: State, measure: RibbonMeasure, available: number): RibbonPlan {
  const groups = measure.groups.map((group) => groupPlan(group, state, measure));
  const width = (state.slim ? measure.scope.slim : measure.scope.full)
    + (state.viewCollapsed ? measure.view.collapsed : measure.view.full)
    + groups.reduce((sum, group) => sum + group.width, 0);
  return {
    slim: state.slim, viewCollapsed: state.viewCollapsed, directIcons: state.directIcons, agentIcons: state.agentIcons,
    groups, width, fits: width <= available + 0.5,
  };
}

function clone(state: State): State {
  return { ...state, fold: new Map(state.fold), shrunk: new Set(state.shrunk), collapsed: new Set(state.collapsed) };
}

/** The ribbon's layout for `available` pixels; `fits` is false only when even the last step is too wide. */
export function planRibbon(measure: RibbonMeasure, available: number): RibbonPlan {
  const state: State = {
    slim: false, viewCollapsed: false, directIcons: false, agentIcons: false,
    fold: new Map(), shrunk: new Set(), collapsed: new Set(),
  };
  const fits = () => evaluate(state, measure, available).fits;
  const done = (): RibbonPlan => refill(state, measure, available);
  if (fits()) return done();
  // Right to left: the groups a person reaches for least give way first.
  const rightToLeft = [...measure.groups].reverse();

  state.slim = true; state.viewCollapsed = true;
  if (fits()) return done();

  for (const group of rightToLeft) {
    const keep = firstColumnCount(group.items, false);
    while ((state.fold.get(group.key) ?? 0) < group.items.length - keep) {
      state.fold.set(group.key, (state.fold.get(group.key) ?? 0) + 1);
      if (fits()) return done();
    }
  }
  for (const group of rightToLeft) {
    if (!group.items.some((item) => item.prominent)) continue;
    state.shrunk.add(group.key);
    // Drawn small, a group's first column may hold more: keep at least that column.
    const keep = firstColumnCount(group.items, true);
    state.fold.set(group.key, Math.min(state.fold.get(group.key) ?? 0, Math.max(0, group.items.length - keep)));
    if (fits()) return done();
  }
  state.directIcons = true;
  if (fits()) return done();

  const late = new Set(["new", "use"]);
  for (const group of rightToLeft.filter((item) => !late.has(item.key))) {
    state.collapsed.add(group.key);
    if (fits()) return done();
  }
  state.agentIcons = true;
  if (fits()) return done();
  for (const group of rightToLeft.filter((item) => late.has(item.key))) {
    state.collapsed.add(group.key);
    if (fits()) return done();
  }
  return evaluate(state, measure, available);
}

/** Bring folded actions back, left to right, while the ribbon still fits. */
function refill(state: State, measure: RibbonMeasure, available: number): RibbonPlan {
  const trial = clone(state);
  for (const group of measure.groups) {
    while ((trial.fold.get(group.key) ?? 0) > 0) {
      trial.fold.set(group.key, (trial.fold.get(group.key) ?? 0) - 1);
      if (!evaluate(trial, measure, available).fits) { trial.fold.set(group.key, (trial.fold.get(group.key) ?? 0) + 1); break; }
    }
  }
  return evaluate(trial, measure, available);
}
