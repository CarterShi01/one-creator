export interface DesktopStatus {
  readonly connectionEpoch?: number;
  readonly notifications: { readonly enabled: boolean; readonly supported: boolean; readonly error: string | null };
  readonly shortcut: { readonly accelerator: string; readonly registered: boolean; readonly error: string | null };
  readonly autostart: { readonly enabled: boolean; readonly supported: boolean; readonly error: string | null };
  readonly storageError: string | null;
}
export interface DesktopConfiguration { readonly notifications?: boolean; readonly shortcut?: string; readonly autostart?: boolean; }
export interface DesktopBridge {
  state(operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  configure(input: DesktopConfiguration, operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  notify(operationId?: string | null, connectionEpoch?: number | null): Promise<{ shown: boolean; connectionEpoch?: number }>;
  observe(listener: (state: DesktopStatus) => void): () => void;
}
