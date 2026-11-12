/**
 * The native OC client host as exposed by the Electron preload (`window.oc`).
 *
 * Every member is validated again in the main process. The page never sees the
 * device credential: data requests go through `api.request`, which the main
 * process sends to the connected server with the credential attached.
 */
export interface NativeApiRequest {
  readonly path: string;
  readonly method?: string;
  readonly headers?: Record<string, string>;
  readonly body?: string;
}

export interface NativeApiResponse {
  readonly status: number;
  readonly headers: Record<string, string>;
  readonly body: string;
  /** Present for non-text bodies (for example a space export zip). */
  readonly bodyEncoding?: "base64";
}

export type AuthPhase = "signed_out" | "waiting" | "signed_in" | "unavailable";

export interface AuthState {
  readonly phase: AuthPhase;
  readonly origin: string | null;
  readonly account?: string | null;
  readonly label?: string | null;
  readonly error?: string;
}

export interface ServerCompatibility {
  readonly compatible: boolean;
  readonly reason?: string;
  readonly productVersion?: string | null;
}

export interface ConnectionState {
  readonly mode?: "create" | "join" | null;
  readonly endpoint?: string | null;
  readonly phase?: string;
  readonly viewerOnly?: boolean;
  readonly authorization?: { readonly verificationUrl?: string | null } | null;
  readonly local?: { readonly installed?: boolean } | null;
  readonly [key: string]: unknown;
}

export interface RuntimeResult {
  readonly state?: ConnectionState;
  readonly doctor?: {
    readonly host_ready?: boolean;
    readonly checks?: readonly { readonly status: string; readonly summary: string; readonly remediation?: string }[];
    readonly failures?: readonly string[];
  };
  readonly verificationUrl?: string | null;
  readonly safeToUninstall?: boolean;
  readonly [key: string]: unknown;
}

export type UpdatePhase = "unsupported" | "idle" | "checking" | "access-required" | "up-to-date"
  | "available" | "downloading" | "downloaded" | "installing" | "error";

export interface UpdateState {
  readonly phase: UpdatePhase;
  readonly currentVersion: string;
  readonly availableVersion: string | null;
  readonly channel: string | null;
  readonly releaseNotes: readonly string[];
  readonly progress: number;
  readonly needsPreviewCode: boolean;
  readonly rollbackReady: boolean;
  readonly rollbackIssue: string | null;
  readonly lastUpdate: {
    readonly status: "started" | "accepted" | "rolled-back" | "rollback-failed" | "failed";
    readonly observedAt: string;
    readonly candidateVersion: string;
    readonly rollbackVersion: string;
    readonly failure: string | null;
  } | null;
  readonly error: string | null;
  readonly signature?: "Valid" | "NotSigned";
}

export interface NativeHost {
  readonly platform: string;
  readonly api: { request(request: NativeApiRequest): Promise<NativeApiResponse> };
  readonly auth: {
    status(): Promise<AuthState>;
    signIn(): Promise<AuthState>;
    cancel(): Promise<AuthState>;
    signOut(): Promise<AuthState>;
    onChange(listener: (state: AuthState) => void): () => void;
  };
  readonly server: {
    invoke(action: string, input?: Record<string, unknown>): Promise<RuntimeResult>;
    compatibility(): Promise<ServerCompatibility>;
    onState(listener: (state: ConnectionState) => void): () => void;
  };
  readonly updates?: {
    status(): Promise<UpdateState>;
    check(): Promise<UpdateState>;
    authorize(code: string): Promise<UpdateState>;
    download(): Promise<UpdateState>;
    install(): Promise<UpdateState>;
    onChange(listener: (state: UpdateState) => void): () => void;
  };
  openAccount(): Promise<void>;
  openExternal(url: string): Promise<{ opened: boolean }>;
  /** Show a local folder in the system file manager (local server only; older hosts lack it). */
  openPath?(path: string): Promise<{ opened: boolean }>;
  openMenu(): Promise<void>;
}

export function nativeHost(target: Window = window): NativeHost | null {
  const host = (target as Window & { oc?: NativeHost }).oc;
  return host && typeof host === "object" && host.api && host.server ? host : null;
}

function base64Bytes(value: string): Uint8Array<ArrayBuffer> {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
}

/** A `fetch` that sends `/v1` data requests through the main process. */
export function nativeFetch(host: NativeHost): typeof globalThis.fetch {
  return async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "oc-app://workspace");
    const headers: Record<string, string> = {};
    new Headers(init.headers).forEach((value, key) => { headers[key] = value; });
    if (init.body !== undefined && init.body !== null && typeof init.body !== "string") {
      throw new TypeError("OC 客户端只支持文本请求体。");
    }
    const response = await host.api.request({
      path: `${url.pathname}${url.search}`,
      method: init.method ?? "GET",
      headers,
      ...(typeof init.body === "string" ? { body: init.body } : {}),
    });
    if (response.status === 0) throw new TypeError("OC 服务端暂不可达");
    const empty = response.status === 204 || response.status === 304 || (init.method ?? "GET").toUpperCase() === "HEAD";
    const body = empty ? null : response.bodyEncoding === "base64" ? base64Bytes(response.body) : response.body;
    return new Response(body, { status: response.status, headers: response.headers });
  };
}
