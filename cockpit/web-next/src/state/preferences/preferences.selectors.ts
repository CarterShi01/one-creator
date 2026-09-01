import type { PreferencesStore } from "./preferences.store";

export const selectTheme = (state: PreferencesStore) => state.theme;
export const selectDensity = (state: PreferencesStore) => state.density;
export const selectContextNavCollapsed = (state: PreferencesStore) => state.contextNavCollapsed;
export const selectPreferencesHydrated = (state: PreferencesStore) => state.hydrated;
