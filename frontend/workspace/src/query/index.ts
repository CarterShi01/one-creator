export { admissionApi, ApiClient, apiClient, deviceAuthorizationApi, probeApi } from "./api-client";
export { safeOrigin, serverInfoApi, serverInfoQueries } from "./server-info.api";
export type { ServerInfo } from "./server-info.api";
export type { ApiClientOptions, HealthProbe, PrincipalProbe } from "./api-client";
export { invalidateAfterReceipt, queryClient } from "./client";
export { queryKeys } from "./keys";
export { actionsApi, actionsQueries } from "./actions.api";
export { actionSentence, actionsFor, actionTargetLabel } from "./views/agent-actions";
export type { ActionTarget } from "./views/agent-actions";
export {
  actionCommandDetail, actionCommandId, actionGlyph, actionGroupOf, actionKindOf, actionOrderOf,
  emptyStateAction, ribbonActions, ribbonGroups, ribbonSentence, RIBBON_GROUP_LABELS,
} from "./views/resource-actions";
export type { ResourceModule, RibbonGroup } from "./views/resource-actions";
export {
  filterReview, REVIEW_KIND_LABELS, reviewFromAttention, reviewFromDrafts, reviewFromRuns, reviewFromSessions,
} from "./views/resource-review";
export type { ReviewItem, ReviewKind, ReviewObject } from "./views/resource-review";
export {
  activityFromAgentChanges, activityFromHistory, activityPath, actorLabel, changeNotices, filterActivity,
  freshPaths, markReceipts, whenLabel,
} from "./views/resource-activity";
export type { ActivityEntry, ChangeNotice } from "./views/resource-activity";
export { probeQueries } from "./probe.queries";
export { spaceApi } from "./space.api";
export { spaceQueries } from "./space.queries";
export { workApi } from "./work.api";
export { workQueries } from "./work.queries";
export { messageApi } from "./message.api";
export { messageQueries } from "./message.queries";
export { hubApi } from "./hub.api";
export { hubQueries } from "./hub.queries";
export { useSeen } from "./hub.seen";
export { messageHref, messageTarget, messageTaskLink } from "./message-navigation";
export { informationQueries } from "./information.queries";
export { systemApi } from "./system.api";
export { systemQueries } from "./system.queries";
export type { AccountMember, HandRecord, MembersPage, MyAccess, ProjectMembership, ProjectRole, TenantRole } from "./system.api";
export { automationQueries } from "./resident.queries";
export { residentApi } from "./resident.api";
export { agentApi } from "./agent.api";
export { agentQueries } from "./agent.queries";
export { agentKnowledgeApi } from "./agent-knowledge.api";
export { agentKnowledgeQueries } from "./agent-knowledge.queries";
export { notificationsApi } from "./notifications.api";
export type { NotificationCapabilities, NotificationSubscriptionSummary } from "./notifications.api";
export { operationsApi } from "./operations.api";
export { operationsQueries } from "./operations.queries";
export type { GraphDiff, GraphHistory, GraphRevision, GraphStatus, TeamGraphReview, TeamGraphReviewResult } from "./operations.api";
export { agentConnectCommands, agentConnectSentence, autopilotInstallCommand, durationLabel, instantLabel, leaseStateLabel, machineLoadLabel, reachabilityLabel, taskDetailHref, taskFromRef, taskProjectLabel, unattendedMachines, type AgentConnectCommand } from "./views/dispatch";
export { mobileNextQueries } from "./mobile-next.queries";
export type { MutationReceipt, RemoteState } from "@frontend/frontend-core";
export { spaceFilesApi } from "./space-files.api";
export { spaceFilesQueries } from "./space-files.queries";
export { bytesToBase64, localSpacePath, projectResourceTarget, sizeLabel, spaceArea, spaceFileEditable, spaceParent } from "./views/space-files";
export type { SpaceArea, SpaceEntry, SpaceFile, SpaceHistoryEntry, SpaceImportPreview, SpaceImportReceipt, SpaceTree, SpaceVersion } from "./views/space-files";
