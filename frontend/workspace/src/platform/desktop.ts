export interface DesktopStatus {
  readonly connectionEpoch?: number;
  readonly notifications: { readonly enabled: boolean; readonly supported: boolean; readonly error: string | null };
  readonly shortcut: { readonly accelerator: string; readonly registered: boolean; readonly error: string | null };
  readonly updates: {
    readonly supported: boolean;
    readonly phase: "unsupported" | "idle" | "checking" | "available" | "current" | "downloading" | "downloaded" | "error";
    readonly version: string | null; readonly percent: number | null; readonly error: string | null;
  };
  readonly storageError: string | null;
}
export interface DesktopConfiguration { readonly notifications?: boolean; readonly shortcut?: string; }
export interface DesktopBridge {
  state(operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  configure(input: DesktopConfiguration, operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  notify(operationId?: string | null, connectionEpoch?: number | null): Promise<{ shown: boolean; connectionEpoch?: number }>;
  checkUpdate(operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  downloadUpdate(operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  installUpdate(operationId?: string | null, connectionEpoch?: number | null): Promise<DesktopStatus>;
  observe(listener: (state: DesktopStatus) => void): () => void;
}
