/** Cockpit-owned cross-Surface patterns begin in M3. */
export {
  AttentionMark,
  PageTabs,
  SectionNavigation,
  ViewNavigation,
  ViewSwitcher,
  AccessibleIndex,
  ContextTrace,
  EvidenceFooter,
  IdentityBand,
  PAGE_SUMMARY_SLOT,
  MobileAppFrame,
  UnsupportedSurfaceHandoff,
} from "./patterns";
export type {
  PageTabItem,
  ViewSwitcherItem,
  AccessibleIndexItem,
  ContextTraceSegment,
  EvidenceItem,
  MobileDestination,
} from "./patterns";
export { HistoryTimeline, LineDiffView } from "./history";
export type { HistoryTimelineItem } from "./history";
export { MarkdownView } from "./markdown";
export { diffStats, lineDiff } from "./line-diff";
export type { DiffLine } from "./line-diff";
export { isMarkdownPath, safeHref, tokenizeInline, tokenizeMarkdown } from "./markdown-tokens";
