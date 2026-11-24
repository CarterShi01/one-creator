export const PREFERENCES_SCHEMA_VERSION = 1;
/** Unused since 2026-11: the palette is a device setting in design/appearance.ts. Kept because it is persisted. */
export type ThemePreference = "system" | "light" | "dark";
export type DensityPreference = "comfortable" | "compact";

export interface PersistedPreferencesV1 {
  readonly version: 1;
  readonly state: {
    readonly theme: ThemePreference;
    readonly density: DensityPreference;
    readonly contextNavCollapsed: boolean;
  };
}

export function migratePreferences(value: unknown): PersistedPreferencesV1 | null {
  if (!value || typeof value !== "object") return null;
  const record = value as { version?: unknown; state?: unknown };
  if (record.version !== 1 || !record.state || typeof record.state !== "object") return null;
  const state = record.state as Record<string, unknown>;
  if (!["system", "light", "dark"].includes(String(state.theme))) return null;
  if (!["comfortable", "compact"].includes(String(state.density))) return null;
  if (typeof state.contextNavCollapsed !== "boolean") return null;
  return {
    version: 1,
    state: {
      theme: state.theme as ThemePreference,
      density: state.density as DensityPreference,
      contextNavCollapsed: state.contextNavCollapsed,
    },
  };
}
