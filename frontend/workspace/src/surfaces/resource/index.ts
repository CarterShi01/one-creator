/**
 * The shared resource page (S5): template, ribbon, hover card, copy strip,
 * Review and Activity rails, direct-action handler table and empty state.
 * Project, Work, Agent and Team move onto it in S6.
 */
export { ResourcePage } from "./resource-page";
export { ResourceExplorer } from "./explorer";
export type { ExplorerSpec } from "./explorer";
export { CollectionGrid } from "./collection-grid";
export { ResourceCard } from "./resource-card";
export { scrollerOf, useCollectionMemory } from "./collection-memory";
export { useReportView } from "./report-view";
export { FreshMark, ResourceEmpty } from "./empty-state";
export { useResourcePage } from "./resource-context";
export type { ResourcePageState } from "./resource-context";
export { ReviewCard, decidePlan, decidePromotion, decideTeamDraft } from "./review-rail";
export {
  BUILTIN_DIRECT_ACTIONS, confirmAndCall, directActionHandler, knowsCommand, navigateHandler, projectHistoryHref,
  registerDirectActions, runDirectAction,
} from "./direct-actions";
export type { ConfirmRequest, DirectActionContext, DirectActionHandler } from "./direct-actions";
