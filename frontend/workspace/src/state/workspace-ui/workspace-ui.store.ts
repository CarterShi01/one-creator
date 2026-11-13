import { createStore, type StateCreator } from "zustand/vanilla";
import { createJSONStorage, persist } from "zustand/middleware";
import { persistenceKey } from "../persistence/namespace";
import { recordDiagnostic } from "../../platform/diagnostics";
import { peekRequestEpoch } from "../../platform/request-context";

export interface WorkspaceUiState { readonly expandedNodeIds: ReadonlySet<string>; readonly detailPaneSize: number; }
export interface WorkspaceUiActions {
  setNodeExpanded(id: string, expanded: boolean): void;
  setDetailPaneSize(size: number): void;
  reset(): void;
}
export type WorkspaceUiStore = WorkspaceUiState & WorkspaceUiActions;
const defaults: WorkspaceUiState = { expandedNodeIds: new Set(), detailPaneSize: 420 };

interface SerializedUi { readonly expandedNodeIds: readonly string[]; readonly detailPaneSize: number; }

export function createWorkspaceUiStore(initial: Partial<WorkspaceUiState> = {}, namespace?: string) {
  const creator: StateCreator<WorkspaceUiStore> = (set) => ({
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
  });
  if (!namespace) return createStore<WorkspaceUiStore>()(creator);
  const epoch = peekRequestEpoch();
  let warned = false;
  const failure = () => {
    if (warned) return;
    warned = true;
    recordDiagnostic("error", { event: "window-state-error", error: "Error" }, null);
    console.warn("OC workspace view restoration unavailable");
  };
  return createStore<WorkspaceUiStore>()(persist(creator, {
    name: persistenceKey("next", namespace, "workspace-ui", 1),
    version: 1,
    storage: createJSONStorage<SerializedUi>(() => ({
      getItem: (key) => { try { return window.sessionStorage.getItem(key); } catch { failure(); return null; } },
      setItem: (key, value) => {
        if (peekRequestEpoch() !== epoch) return;
        try { window.sessionStorage.setItem(key, value); } catch { failure(); }
      },
      removeItem: (key) => { try { window.sessionStorage.removeItem(key); } catch { failure(); } },
    })),
    partialize: (state): SerializedUi => ({ expandedNodeIds: [...state.expandedNodeIds], detailPaneSize: state.detailPaneSize }),
    merge: (value: unknown, current) => {
      if (value === undefined) return current;
      if (!value || typeof value !== "object" || !("expandedNodeIds" in value) || !Array.isArray(value.expandedNodeIds)
        || !value.expandedNodeIds.every((id) => typeof id === "string")
        || !("detailPaneSize" in value) || typeof value.detailPaneSize !== "number" || !Number.isFinite(value.detailPaneSize)) {
        throw new TypeError("Invalid workspace UI state");
      }
      return { ...current, expandedNodeIds: new Set<string>(value.expandedNodeIds),
        detailPaneSize: Math.max(280, Math.min(960, value.detailPaneSize)) };
    },
    onRehydrateStorage: () => (_state, error) => {
      if (error) failure();
    },
  }));
}
