import { createStore, type StateCreator } from "zustand/vanilla";
import { createJSONStorage, persist } from "zustand/middleware";
import { persistenceKey } from "../persistence/namespace";
import { recordDiagnostic } from "../../platform/diagnostics";
import { peekRequestEpoch } from "../../platform/request-context";

/**
 * Where a resource's first screen was left (resource-experience spec 4.3): the
 * frozen card order, how many cards were shown, the scroll position and the
 * card that was opened. Device-local view state, never part of a shared link;
 * the store's namespace already separates OC addresses and accounts.
 */
export interface CollectionMemory {
  readonly order?: readonly string[];
  readonly shown?: number;
  readonly scrollTop?: number;
  readonly scrollLeft?: number;
  readonly focus?: string;
  /** Kanban columns: pages loaded per column. */
  readonly pages?: Readonly<Record<string, number>>;
}

export interface WorkspaceUiState {
  readonly expandedNodeIds: ReadonlySet<string>;
  readonly detailPaneSize: number;
  readonly collections: Readonly<Record<string, CollectionMemory>>;
}
export interface WorkspaceUiActions {
  setNodeExpanded(id: string, expanded: boolean): void;
  setDetailPaneSize(size: number): void;
  rememberCollection(key: string, patch: CollectionMemory): void;
  /** Forget every collection whose key starts with `prefix` (a module entered afresh). */
  forgetCollections(prefix: string): void;
  reset(): void;
}
export type WorkspaceUiStore = WorkspaceUiState & WorkspaceUiActions;
const defaults: WorkspaceUiState = { expandedNodeIds: new Set(), detailPaneSize: 420, collections: {} };

interface SerializedUi {
  readonly expandedNodeIds: readonly string[];
  readonly detailPaneSize: number;
  readonly collections?: Readonly<Record<string, CollectionMemory>>;
}

/** At most this many collections are remembered; the oldest keys go first. */
const MAX_COLLECTIONS = 24;

function cleanMemory(value: unknown): CollectionMemory | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const row = value as Record<string, unknown>;
  const memory: { -readonly [K in keyof CollectionMemory]: CollectionMemory[K] } = {};
  if (Array.isArray(row.order) && row.order.every((id) => typeof id === "string")) memory.order = row.order.slice(0, 2000) as string[];
  for (const key of ["shown", "scrollTop", "scrollLeft"] as const) {
    if (typeof row[key] === "number" && Number.isFinite(row[key]) && (row[key] as number) >= 0) memory[key] = row[key] as number;
  }
  if (typeof row.focus === "string") memory.focus = row.focus;
  if (row.pages && typeof row.pages === "object" && !Array.isArray(row.pages)) {
    const pages = Object.entries(row.pages as Record<string, unknown>)
      .filter((entry): entry is [string, number] => typeof entry[1] === "number" && Number.isInteger(entry[1]) && entry[1] > 0 && entry[1] < 1000);
    if (pages.length) memory.pages = Object.fromEntries(pages);
  }
  return memory;
}

function cleanCollections(value: unknown): Record<string, CollectionMemory> {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const rows = Object.entries(value as Record<string, unknown>).flatMap(([key, item]) => {
    const memory = cleanMemory(item);
    return memory ? [[key, memory] as const] : [];
  });
  return Object.fromEntries(rows.slice(-MAX_COLLECTIONS));
}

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
  collections: initial.collections ?? defaults.collections,
  rememberCollection: (key, patch) => set((state) => {
    const { [key]: before, ...rest } = state.collections;
    const merged = cleanMemory({ ...before, ...patch });
    if (!merged) return state;
    // Most recent last, so trimming drops the oldest.
    return { collections: cleanCollections({ ...rest, [key]: merged }) };
  }),
  forgetCollections: (prefix) => set((state) => {
    const kept = Object.entries(state.collections).filter(([key]) => !key.startsWith(prefix));
    return kept.length === Object.keys(state.collections).length ? state : { collections: Object.fromEntries(kept) };
  }),
  reset: () => set({ expandedNodeIds: new Set(), detailPaneSize: defaults.detailPaneSize, collections: {} }),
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
    partialize: (state): SerializedUi => ({ expandedNodeIds: [...state.expandedNodeIds], detailPaneSize: state.detailPaneSize,
      collections: state.collections }),
    merge: (value: unknown, current) => {
      if (value === undefined) return current;
      if (!value || typeof value !== "object" || !("expandedNodeIds" in value) || !Array.isArray(value.expandedNodeIds)
        || !value.expandedNodeIds.every((id) => typeof id === "string")
        || !("detailPaneSize" in value) || typeof value.detailPaneSize !== "number" || !Number.isFinite(value.detailPaneSize)) {
        throw new TypeError("Invalid workspace UI state");
      }
      return { ...current, expandedNodeIds: new Set<string>(value.expandedNodeIds),
        detailPaneSize: Math.max(280, Math.min(960, value.detailPaneSize)),
        // Older stored state has no collections; a malformed entry is dropped, not fatal.
        collections: cleanCollections("collections" in value ? value.collections : undefined) };
    },
    onRehydrateStorage: () => (_state, error) => {
      if (error) failure();
    },
  }));
}
