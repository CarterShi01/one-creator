import { createContext, useContext, useEffect, useRef, type ReactNode } from "react";
import { useStore } from "zustand";
import type { StoreApi } from "zustand/vanilla";
import { createPreferencesStore, type PreferencesStore } from "./preferences.store";

const PreferencesContext = createContext<StoreApi<PreferencesStore> | null>(null);

export function PreferencesProvider({ channel, principalScope, children }: {
  readonly channel: string;
  readonly principalScope: string;
  readonly children: ReactNode;
}) {
  const storeRef = useRef<StoreApi<PreferencesStore> | null>(null);
  storeRef.current ??= createPreferencesStore({ channel, principalScope });
  useEffect(() => { storeRef.current?.getState().hydrate(); }, []);
  return <PreferencesContext.Provider value={storeRef.current}>{children}</PreferencesContext.Provider>;
}

export function usePreferences<T>(selector: (state: PreferencesStore) => T): T {
  const store = useContext(PreferencesContext);
  if (!store) throw new Error("usePreferences must be used inside PreferencesProvider");
  return useStore(store, selector);
}
