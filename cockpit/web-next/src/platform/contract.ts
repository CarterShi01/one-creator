export type PlatformKind = "browser" | "capacitor-ios" | "tauri-windows";

export interface SafeAreaInsets { readonly top: number; readonly right: number; readonly bottom: number; readonly left: number; }
export interface PickedFile { readonly name: string; readonly type: string; readonly bytes: Uint8Array; }
export interface SaveFileInput { readonly suggestedName: string; readonly type: string; readonly bytes: Uint8Array; }
export interface NotificationInput { readonly title: string; readonly body?: string; }
export interface ShareInput { readonly title?: string; readonly text?: string; readonly url?: string; }

export interface PlatformCapabilities {
  readonly filePicker: boolean;
  readonly fileSave: boolean;
  readonly notifications: boolean;
  readonly share: boolean;
  readonly embeddedWorkbench: boolean;
}

export interface PlatformBridge {
  readonly kind: PlatformKind;
  readonly capabilities: PlatformCapabilities;
  readonly safeArea: SafeAreaInsets;
  openExternal(url: string): Promise<void>;
  copyText(text: string): Promise<void>;
  pickFile(accept?: readonly string[]): Promise<PickedFile | null>;
  saveFile(input: SaveFileInput): Promise<boolean>;
  notify(input: NotificationInput): Promise<boolean>;
  share(input: ShareInput): Promise<boolean>;
  handleDeepLink(listener: (url: URL) => void): () => void;
}
