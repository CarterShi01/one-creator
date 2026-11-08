import type { AppSessionStore } from "./app-session.store";

export const selectCommandPaletteOpen = (state: AppSessionStore) => state.commandPaletteOpen;
export const selectAppOverlay = (state: AppSessionStore) => state.overlay;
export const selectAppSessionActions = (state: AppSessionStore) => ({
  setCommandPaletteOpen: state.setCommandPaletteOpen,
  showOverlay: state.showOverlay,
  closeOverlay: state.closeOverlay,
  reset: state.reset,
});
