import { createStore } from "zustand/vanilla";

export interface WorkspaceUiState { readonly expandedNodeIds: ReadonlySet<string>; readonly detailPaneSize: number; }
export interface WorkspaceUiActions {
  setNodeExpanded(id: string, expanded: boolean): void;
  setDetailPaneSize(size: number): void;
  reset(): void;
}
export type WorkspaceUiStore = WorkspaceUiState & WorkspaceUiActions;
const defaults: WorkspaceUiState = { expandedNodeIds: new Set(), detailPaneSize: 420 };

export const createWorkspaceUiStore = (initial: Partial<WorkspaceUiState> = {}) => createStore<WorkspaceUiStore>()((set) => ({
  expandedNodeIds: initial.expandedNodeIds ?? defaults.expandedNodeIds,
  detailPaneSize: initial.detailPaneSize ?? defaults.detailPaneSize,
  setNodeExpanded: (id, expanded) => set((state) => {
    if (state.expandedNodeIds.has(id) === expanded) return state;
    const expandedNodeIds = new Set(state.expandedNodeIds);
    if (expanded) expandedNodeIds.add(id); else expandedNodeIds.delete(id);
    return { expandedNodeIds };
  }),
  setDetailPaneSize: (detailPaneSize) => set({ detailPaneSize: Math.max(280, Math.min(960, detailPaneSize)) }),
  reset: () => set({ expandedNodeIds: new Set(), detailPaneSize: defaults.detailPaneSize }),
}));
