import type { DiagnosticsBridge } from "./diagnostics";
import type { QueryPersistenceBridge } from "./query-persistence";
import type { ResourceChangeBridge } from "./resource-changes";
import type { CommandMenuBridge } from "./commands";
import type { DesktopBridge } from "./desktop";
import type { HostingBridge } from "./hosting";
import type { AppUpdateBridge } from "./app-updates";
import type { ConnectionBridge } from "./connection";

export type PlatformKind = "desktop" | "browser" | "mobile-web";

export interface SafeAreaInsets { readonly top: number; readonly right: number; readonly bottom: number; readonly left: number; }
export interface PickedFile { readonly name: string; readonly type: string; readonly bytes: Uint8Array; }
export interface SaveFileInput { readonly suggestedName: string; readonly type: string; readonly bytes: Uint8Array; }
export interface NotificationInput { readonly title: string; readonly body?: string; }
export interface ShareInput { readonly title?: string; readonly text?: string; readonly url?: string; }
export interface NetworkState { readonly connected: boolean; readonly type: "wifi" | "cellular" | "none" | "unknown"; }
export type AppLifecycleState = "foreground" | "background";

export interface PlatformCapabilities {
  readonly commands: boolean;
  readonly windows: boolean;
  readonly resourceChanges: boolean;
  readonly queryPersistence: boolean;
  readonly diagnostics: boolean;
  readonly filePicker: boolean;
  readonly fileSave: boolean;
  readonly notifications: boolean;
  readonly updates: boolean;
  readonly globalShortcut: boolean;
  readonly fileDrop: boolean;
  readonly share: boolean;
  /** The host can show its own server-connection settings (native client only). */
  readonly connectionSettings: boolean;
  /** The host can show a local folder in the system file manager (desktop client, local server). */
  readonly openPath: boolean;
}

export interface PlatformBridge {
  readonly desktop: DesktopBridge | null;
  /** Hosting Agents on this computer; only the desktop client has it. */
  readonly hosting: HostingBridge | null;
  /** Updating this OC application; the installed Windows and macOS client only. */
  readonly updates: AppUpdateBridge | null;
  /** This computer's connection to its host; the installed client only. */
  readonly connection: ConnectionBridge | null;
  readonly commands: CommandMenuBridge | null;
  readonly resourceChanges: ResourceChangeBridge | null;
  readonly queryPersistence: QueryPersistenceBridge | null;
  readonly diagnostics: DiagnosticsBridge | null;
  readonly kind: PlatformKind;
  readonly capabilities: PlatformCapabilities;
  readonly safeArea: SafeAreaInsets;
  openExternal(url: string): Promise<void>;
  /** Open official Account management (browser: the official origin's /account). */
  openAccount(): Promise<void>;
  /**
   * Open 连接 (or, with `updates`, 应用设置 › 关于与更新). With `recovery` the Workspace
   * itself could not open, so the application's own connection screen is shown instead.
   * A no-op where unsupported.
   */
  openConnection(options?: { readonly updates?: boolean; readonly recovery?: boolean }): Promise<void>;
  openWindow(href: string): Promise<boolean>;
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
  observeFileDrop(listener: (files: readonly File[]) => void): () => void;
  handleDeepLink(listener: (url: URL) => void): () => void;
}
