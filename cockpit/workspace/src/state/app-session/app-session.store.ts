import { createStore } from "zustand/vanilla";

export interface AppOverlay { readonly id: string; readonly payload?: Readonly<Record<string, string>>; }
export interface AppSessionState { readonly commandPaletteOpen: boolean; readonly overlay: AppOverlay | null; }
export interface AppSessionActions {
  setCommandPaletteOpen(open: boolean): void;
  showOverlay(overlay: AppOverlay): void;
  closeOverlay(): void;
  reset(): void;
}
export type AppSessionStore = AppSessionState & AppSessionActions;

const initialState: AppSessionState = { commandPaletteOpen: false, overlay: null };

export const createAppSessionStore = () => createStore<AppSessionStore>()((set) => ({
  ...initialState,
  setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
  showOverlay: (overlay) => set({ overlay }),
  closeOverlay: () => set({ overlay: null }),
  reset: () => set(initialState),
}));
