import { createContext, useContext, useRef, type ReactNode } from "react";
import { useStore } from "zustand";
import { createWorkspaceUiStore, type WorkspaceUiState, type WorkspaceUiStore } from "./workspace-ui.store";
import type { StoreApi } from "zustand/vanilla";

const WorkspaceUiContext = createContext<StoreApi<WorkspaceUiStore> | null>(null);

export function WorkspaceUiProvider({ children, initial }: { readonly children: ReactNode; readonly initial?: Partial<WorkspaceUiState> }) {
  const storeRef = useRef<StoreApi<WorkspaceUiStore> | null>(null);
  storeRef.current ??= createWorkspaceUiStore(initial);
  return <WorkspaceUiContext.Provider value={storeRef.current}>{children}</WorkspaceUiContext.Provider>;
}

export function useWorkspaceUi<T>(selector: (state: WorkspaceUiStore) => T): T {
  const store = useContext(WorkspaceUiContext);
  if (!store) throw new Error("useWorkspaceUi must be used inside WorkspaceUiProvider");
  return useStore(store, selector);
}
