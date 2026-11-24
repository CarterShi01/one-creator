/**
 * The native OC client host as exposed by the Electron preload (`window.oc`).
 *
 * Every member is validated again in the main process. The page never sees the
 * device credential: data requests go through `api.request`, which the main
 * process sends to the connected server with the credential attached.
 */
export interface NativeApiRequest {
  readonly connectionEpoch?: number | null;
  readonly operationId?: string | null;
  readonly path: string;
  readonly method?: string;
  readonly headers?: Record<string, string>;
  readonly body?: string;
}

export interface NativeApiResponse {
  readonly connectionEpoch?: number;
  readonly status: number;
  readonly headers: Record<string, string>;
  readonly body: string;
  /** Present for non-text bodies (for example a space export zip). */
  readonly bodyEncoding?: "base64";
}

export type AuthPhase = "signed_out" | "waiting" | "signed_in" | "unavailable";

export interface AuthState {
  readonly connectionEpoch?: number;
  readonly phase: AuthPhase;
  readonly origin: string | null;
  readonly account?: string | null;
  readonly label?: string | null;
  readonly error?: string;
  /** Why the last sign-in ended without a credential; cleared by the next attempt. */
  readonly failure?: string;
}

export interface ServerCompatibility {
  readonly connectionEpoch?: number;
  readonly compatible: boolean;
  readonly reason?: string;
  readonly productVersion?: string | null;
}

export interface ConnectionState {
  readonly mode?: "create" | "join" | null;
  readonly endpoint?: string | null;
  readonly phase?: string;
  readonly viewerOnly?: boolean;
  readonly authorization?: {
    readonly verificationUrl?: string | null;
    /** Start of this OC's public key fingerprint; the claim page shows the same. */
    readonly securityCode?: string | null;
  } | null;
  readonly local?: { readonly installed?: boolean } | null;
  readonly [key: string]: unknown;
}

export interface RuntimeResult {
  readonly connectionEpoch?: number;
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

export type UpdatePhase = "unsupported" | "idle" | "checking" | "up-to-date"
  | "available" | "downloading" | "downloaded" | "installing" | "error";

export interface UpdateState {
  readonly phase: UpdatePhase;
  readonly currentVersion: string;
  readonly availableVersion: string | null;
  readonly channel: string | null;
  readonly releaseNotes: readonly string[];
  readonly progress: number;
  readonly rollbackReady: boolean;
  readonly rollbackIssue: string | null;
  readonly lastUpdate: {
    readonly status: "started" | "accepted" | "rolled-back" | "interrupted" | "rollback-failed" | "failed";
    readonly observedAt: string;
    readonly candidateVersion: string;
    readonly rollbackVersion: string;
    readonly failure: string | null;
  } | null;
  readonly error: string | null;
  /** A plain statement that is not an error, e.g. that this release has no installer for this system yet. */
  readonly notice?: string | null;
  /** Windows reports Authenticode status; macOS reports NotSigned, AdHoc or DeveloperID:<team>. */
  readonly signature?: string;
}

export interface NativeHost {
  readonly desktop?: import("@/platform/desktop").DesktopBridge;
  readonly hosting?: import("@/platform/hosting").HostingBridge;
  readonly commands?: import("@/platform/commands").CommandMenuBridge;
  readonly windows?: {
    open(href: string, operationId?: string | null, connectionEpoch?: number | null): Promise<{ opened: boolean; id: string; connectionEpoch?: number }>;
  };
  onNavigate?(listener: (href: string) => void): () => void;
  readonly resourceChanges?: import("@/platform/resource-changes").ResourceChangeBridge;
  readonly queryPersistence?: QueryPersistenceBridge;
  readonly diagnostics?: DiagnosticsBridge;
  readonly platform: string;
  /** Full-screen state of this window. macOS takes its window buttons away in full screen. */
  readonly windowState?: {
    read(): Promise<{ readonly fullScreen: boolean }>;
    observe(listener: (state: { readonly fullScreen: boolean }) => void): () => void;
    /** Hosts older than 外观 do not have it. */
    setColors?(colors: { readonly background: string; readonly header: string; readonly symbol: string }): Promise<{ readonly applied: boolean }>;
  };
  readonly api: { request(request: NativeApiRequest): Promise<NativeApiResponse> };
  readonly auth: {
    status(operationId?: string | null, connectionEpoch?: number | null): Promise<AuthState>;
    signIn(operationId?: string | null, connectionEpoch?: number | null): Promise<AuthState>;
    /** Shows the pending approval again; never starts a second flow. */
    reopen?(operationId?: string | null, connectionEpoch?: number | null): Promise<AuthState>;
    cancel(operationId?: string | null, connectionEpoch?: number | null): Promise<AuthState>;
    signOut(operationId?: string | null, connectionEpoch?: number | null): Promise<AuthState>;
    onChange(listener: (state: AuthState) => void): () => void;
  };
  readonly server: {
    invoke(action: string, input?: Record<string, unknown>, operationId?: string | null, connectionEpoch?: number | null): Promise<RuntimeResult>;
    compatibility(operationId?: string | null, connectionEpoch?: number | null): Promise<ServerCompatibility>;
    onState(listener: (state: ConnectionState) => void): () => void;
  };
  readonly updates?: {
    status(operationId?: string | null, connectionEpoch?: number | null): Promise<UpdateState>;
    check(operationId?: string | null, connectionEpoch?: number | null): Promise<UpdateState>;
    download(operationId?: string | null, connectionEpoch?: number | null): Promise<UpdateState>;
    install(operationId?: string | null, connectionEpoch?: number | null): Promise<UpdateState>;
    onChange(listener: (state: UpdateState) => void): () => void;
  };
  openAccount(operationId?: string | null, connectionEpoch?: number | null): Promise<void>;
  /** Opens the account page to choose which of the person's OC this computer connects to. */
  chooseAccountOc?(operationId?: string | null, connectionEpoch?: number | null): Promise<void>;
  /** The OC the person just chose there, once; null when nothing was chosen from here. */
  takeChosenOc?(operationId?: string | null, connectionEpoch?: number | null): Promise<{ readonly origin: string | null }>;
  /** Opens the pending claim page of the OC on this computer; the address comes from that OC. */
  openOwnerClaim?(operationId?: string | null, connectionEpoch?: number | null): Promise<{ opened: boolean }>;
  openExternal(url: string, operationId?: string | null, connectionEpoch?: number | null): Promise<{ opened: boolean }>;
  /** Show a local folder in the system file manager (local server only; older hosts lack it). */
  openPath?(path: string, operationId?: string | null, connectionEpoch?: number | null): Promise<{ opened: boolean }>;
  openMenu(operationId?: string | null, connectionEpoch?: number | null): Promise<void>;
}

const boundHosts = new WeakMap<NativeHost, NativeHost>();

function bindHost(host: NativeHost, operation: () => string | null, peer = requestConnectionEpoch, advance: (epoch: number) => void = () => {}) : NativeHost {
  const track = async <T extends { readonly connectionEpoch?: number }>(result: Promise<T>, changesScope = false): Promise<T> => {
    const value = await result;
    if (changesScope && typeof value.connectionEpoch === "number") advance(value.connectionEpoch);
    return value;
  };
  return {
    ...host,
    ...(host.desktop ? { desktop: {
      ...host.desktop,
      state: (id = operation(), epoch = peer()) => track(host.desktop!.state(id, epoch)),
      configure: (input: import("@/platform/desktop").DesktopConfiguration, id = operation(), epoch = peer()) => track(host.desktop!.configure(input, id, epoch)),
      notify: (id = operation(), epoch = peer()) => track(host.desktop!.notify(id, epoch)),
      checkUpdate: (id = operation(), epoch = peer()) => track(host.desktop!.checkUpdate(id, epoch)),
      downloadUpdate: (id = operation(), epoch = peer()) => track(host.desktop!.downloadUpdate(id, epoch)),
      installUpdate: (id = operation(), epoch = peer()) => track(host.desktop!.installUpdate(id, epoch)),
    } } : {}),
    ...(host.hosting ? { hosting: {
      ...host.hosting,
      state: (id = operation(), epoch = peer()) => track(host.hosting!.state(id, epoch)),
      enable: (id = operation(), epoch = peer()) => track(host.hosting!.enable(id, epoch)),
      disable: (id = operation(), epoch = peer()) => track(host.hosting!.disable(id, epoch)),
      remove: (id = operation(), epoch = peer()) => track(host.hosting!.remove(id, epoch)),
      addProject: (project: string, id = operation(), epoch = peer()) => track(host.hosting!.addProject(project, id, epoch)),
      removeProject: (project: string, id = operation(), epoch = peer()) => track(host.hosting!.removeProject(project, id, epoch)),
      configure: (settings: Parameters<import("@/platform/hosting").HostingBridge["configure"]>[0], id = operation(), epoch = peer()) => track(host.hosting!.configure(settings, id, epoch)),
      detectAgents: (id = operation(), epoch = peer()) => track(host.hosting!.detectAgents(id, epoch)),
    } } : {}),
    ...(host.windows ? { windows: {
      open: (href: string, id = operation(), epoch = peer()) => track(host.windows!.open(href, id, epoch)),
    } } : {}),
    api: { request: (request) => host.api.request({
      ...request, operationId: request.operationId === undefined ? operation() : request.operationId,
      connectionEpoch: request.connectionEpoch === undefined ? peer() : request.connectionEpoch,
    }) },
    auth: {
      ...host.auth,
      status: (id = operation(), epoch = peer()) => track(host.auth.status(id, epoch)),
      signIn: (id = operation(), epoch = peer()) => track(host.auth.signIn(id, epoch), true),
      ...(host.auth.reopen ? { reopen: (id = operation(), epoch = peer()) => track(host.auth.reopen!(id, epoch)) } : {}),
      cancel: (id = operation(), epoch = peer()) => track(host.auth.cancel(id, epoch), true),
      signOut: (id = operation(), epoch = peer()) => track(host.auth.signOut(id, epoch), true),
    },
    server: {
      ...host.server,
      invoke: (action, input, id = operation(), epoch = peer()) => track(host.server.invoke(action, input, id, epoch),
        // The first status after application launch restores the persisted
        // runtime connection in the native host. That is a scope change too:
        // the immediately following automatic start must use the epoch that
        // status returned, rather than being rejected as a stale request.
        ["status", "create", "connect-view", "disconnect-view", "owner-continue", "start", "stop", "prepare-uninstall"].includes(action)),
      compatibility: (id = operation(), epoch = peer()) => track(host.server.compatibility(id, epoch)),
    },
    ...(host.updates ? { updates: {
      ...host.updates,
      status: (id = operation(), epoch = peer()) => host.updates!.status(id, epoch),
      check: (id = operation(), epoch = peer()) => host.updates!.check(id, epoch),
      download: (id = operation(), epoch = peer()) => host.updates!.download(id, epoch),
      install: (id = operation(), epoch = peer()) => host.updates!.install(id, epoch),
    } } : {}),
    openAccount: (id = operation(), epoch = peer()) => host.openAccount(id, epoch),
    ...(host.chooseAccountOc ? { chooseAccountOc: (id = operation(), epoch = peer()) => host.chooseAccountOc!(id, epoch) } : {}),
    ...(host.takeChosenOc ? { takeChosenOc: (id = operation(), epoch = peer()) => host.takeChosenOc!(id, epoch) } : {}),
    ...(host.openOwnerClaim ? { openOwnerClaim: (id = operation(), epoch = peer()) => host.openOwnerClaim!(id, epoch) } : {}),
    openExternal: (url, id = operation(), epoch = peer()) => host.openExternal(url, id, epoch),
    ...(host.openPath ? { openPath: (path: string, id = operation(), epoch = peer()) => host.openPath!(path, id, epoch) } : {}),
    openMenu: (id = operation(), epoch = peer()) => host.openMenu(id, epoch),
  };
}

export function operationHost(host: NativeHost, operationId = currentOperationId()): NativeHost {
  let epoch = requestConnectionEpoch();
  return bindHost(host, () => operationId, () => epoch, (value) => { epoch = value; });
}

export function nativeHost(target: Window = window): NativeHost | null {
  const host = (target as Window & { oc?: NativeHost }).oc;
  if (!host || typeof host !== "object" || !host.api || !host.server) return null;
  let bound = boundHosts.get(host);
  if (!bound) { bound = bindHost(host, currentOperationId); boundHosts.set(host, bound); }
  return bound;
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
    const diagnosticInit: DiagnosticRequestInit = init;
    const operationId = diagnosticInit.diagnosticOperationId === undefined ? currentOperationId() : diagnosticInit.diagnosticOperationId;
    const started = performance.now();
    let response: NativeApiResponse;
    try { response = await host.api.request({
      connectionEpoch: diagnosticInit.diagnosticConnectionEpoch === undefined ? requestConnectionEpoch() : diagnosticInit.diagnosticConnectionEpoch,
      operationId,
      path: `${url.pathname}${url.search}`,
      method: init.method ?? "GET",
      headers,
      ...(typeof init.body === "string" ? { body: init.body } : {}),
    }); } catch (error) {
      recordDiagnostic("error", { event: "request-failed", stage: "ipc", durationMs: Math.round(performance.now() - started),
        method: init.method ?? "GET", path: url.pathname, error: error instanceof Error ? error.name : "Error" }, operationId);
      throw error;
    }
    recordDiagnostic("host", { event: "request", stage: "ipc", durationMs: Math.round(performance.now() - started),
      method: init.method ?? "GET", path: url.pathname, status: response.status,
      requestId: response.headers["x-request-id"] ?? headers["x-request-id"] }, operationId);
    if (typeof response.connectionEpoch === "number" && response.connectionEpoch !== requestConnectionEpoch()) {
      if (requestConnectionEpoch() !== null && requestAccount() !== null) {
        changeRequestContext(null);
        updateConnectionState({ identityVerified: false, transitioning: true });
        if (typeof globalThis.dispatchEvent === "function") globalThis.dispatchEvent(new Event("cockpit-authentication-required"));
      }
      setRequestConnectionEpoch(response.connectionEpoch);
    }
    if (response.status === 0) throw new TypeError("OC 服务端暂不可达");
    const empty = response.status === 204 || response.status === 304 || (init.method ?? "GET").toUpperCase() === "HEAD";
    const body = empty ? null : response.bodyEncoding === "base64" ? base64Bytes(response.body) : response.body;
    return new Response(body, { status: response.status, headers: response.headers });
  };
}
import { currentOperationId, recordDiagnostic, type DiagnosticsBridge, type DiagnosticRequestInit } from "@/platform/diagnostics";
import type { QueryPersistenceBridge } from "@/platform/query-persistence";
import { changeRequestContext, requestAccount, requestConnectionEpoch, setRequestConnectionEpoch } from "@/platform/request-context";
import { updateConnectionState } from "@/query/connection-state";
