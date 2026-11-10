export type PlatformKind = "desktop" | "browser" | "mobile-web";

export interface SafeAreaInsets { readonly top: number; readonly right: number; readonly bottom: number; readonly left: number; }
export interface PickedFile { readonly name: string; readonly type: string; readonly bytes: Uint8Array; }
export interface SaveFileInput { readonly suggestedName: string; readonly type: string; readonly bytes: Uint8Array; }
export interface NotificationInput { readonly title: string; readonly body?: string; }
export interface ShareInput { readonly title?: string; readonly text?: string; readonly url?: string; }
export interface NetworkState { readonly connected: boolean; readonly type: "wifi" | "cellular" | "none" | "unknown"; }
export type AppLifecycleState = "foreground" | "background";

export interface PlatformCapabilities {
  readonly filePicker: boolean;
  readonly fileSave: boolean;
  readonly notifications: boolean;
  readonly share: boolean;
  /** The host can show its own server-connection settings (native client only). */
  readonly connectionSettings: boolean;
  /** The host can show a local folder in the system file manager (desktop client, local server). */
  readonly openPath: boolean;
}

export interface PlatformBridge {
  readonly kind: PlatformKind;
  readonly capabilities: PlatformCapabilities;
  readonly safeArea: SafeAreaInsets;
  openExternal(url: string): Promise<void>;
  /** Open official Account management (browser: the official origin's /account). */
  openAccount(): Promise<void>;
  /** Open the host's server-connection settings; a no-op where unsupported. */
  openConnection(): Promise<void>;
  copyText(text: string): Promise<void>;
  /** Show a local folder in the system file manager; false where unsupported or refused. */
  openPath(path: string): Promise<boolean>;
  pickFile(accept?: readonly string[]): Promise<PickedFile | null>;
  saveFile(input: SaveFileInput): Promise<boolean>;
  notify(input: NotificationInput): Promise<boolean>;
  share(input: ShareInput): Promise<boolean>;
  getNetworkState(): Promise<NetworkState>;
  observeNetwork(listener: (state: NetworkState) => void): () => void;
  observeLifecycle(listener: (state: AppLifecycleState) => void): () => void;
  handleDeepLink(listener: (url: URL) => void): () => void;
}
