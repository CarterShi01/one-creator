import type { WorkspaceUiStore } from "./workspace-ui.store";

export const selectExpandedNodeIds = (state: WorkspaceUiStore) => state.expandedNodeIds;
export const selectDetailPaneSize = (state: WorkspaceUiStore) => state.detailPaneSize;
