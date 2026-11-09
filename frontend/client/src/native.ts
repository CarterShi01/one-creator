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
  readonly execution?: { readonly owned?: boolean; readonly enabled?: boolean } | null;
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
  openAccount(): Promise<void>;
  openExternal(url: string): Promise<{ opened: boolean }>;
  selectFile(kind: "releaseArchive" | "configFile"): Promise<string | null>;
  openMenu(): Promise<void>;
}

export function nativeHost(target: Window = window): NativeHost | null {
  const host = (target as Window & { oc?: NativeHost }).oc;
  return host && typeof host === "object" && host.api && host.server ? host : null;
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
    return new Response(empty ? null : response.body, { status: response.status, headers: response.headers });
  };
}
