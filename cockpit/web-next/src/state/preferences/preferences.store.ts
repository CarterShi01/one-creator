import { createStore } from "zustand/vanilla";
import { migratePreferences, PREFERENCES_SCHEMA_VERSION, type DensityPreference, type ThemePreference } from "./preferences.migrations";
import { persistenceKey } from "../persistence/namespace";
import { browserStorage, type KeyValueStorage } from "../persistence/storage";

export interface PreferencesState {
  readonly theme: ThemePreference;
  readonly density: DensityPreference;
  readonly contextNavCollapsed: boolean;
  readonly hydrated: boolean;
}
export interface PreferencesActions {
  setTheme(theme: ThemePreference): void;
  setDensity(density: DensityPreference): void;
  setContextNavCollapsed(collapsed: boolean): void;
  hydrate(): void;
  clear(): void;
  reset(): void;
}
export type PreferencesStore = PreferencesState & PreferencesActions;
export interface PreferencesStoreOptions { readonly channel: string; readonly principalScope: string; readonly storage?: KeyValueStorage | null; }

const defaults: PreferencesState = { theme: "system", density: "comfortable", contextNavCollapsed: false, hydrated: false };

export function createPreferencesStore(options: PreferencesStoreOptions) {
  const storage = options.storage === undefined ? browserStorage() : options.storage;
  const key = persistenceKey(options.channel, options.principalScope, "preferences", PREFERENCES_SCHEMA_VERSION);
  const store = createStore<PreferencesStore>()((set) => ({
    ...defaults,
    setTheme: (theme) => set({ theme }),
    setDensity: (density) => set({ density }),
    setContextNavCollapsed: (contextNavCollapsed) => set({ contextNavCollapsed }),
    hydrate: () => {
      try {
        const raw = storage?.getItem(key);
        const migrated = raw ? migratePreferences(JSON.parse(raw) as unknown) : null;
        set(migrated ? { ...migrated.state, hydrated: true } : { hydrated: true });
      } catch {
        storage?.removeItem(key);
        set({ hydrated: true });
      }
    },
    clear: () => { storage?.removeItem(key); set({ ...defaults, hydrated: true }); },
    reset: () => set({ ...defaults, hydrated: true }),
  }));
  store.subscribe((state, previous) => {
    if (!state.hydrated || !storage) return;
    if (state.theme === previous.theme && state.density === previous.density && state.contextNavCollapsed === previous.contextNavCollapsed) return;
    storage.setItem(key, JSON.stringify({
      version: PREFERENCES_SCHEMA_VERSION,
      state: { theme: state.theme, density: state.density, contextNavCollapsed: state.contextNavCollapsed },
    }));
  });
  return store;
}
