import { CockpitApiError, apiErrorKind, type MutationReceipt } from "@frontend/frontend-core";
import { browserLoginUrl, getAuthNavigator } from "../platform/auth";
import { currentOperationId, diagnosticId, recordDiagnostic, withOperation, type DiagnosticRequestInit } from "../platform/diagnostics";
import { changedRequestError, latestPrincipalRequest, nextPrincipalRequest, requestAccount, requestConnectionEpoch, requestEpoch } from "../platform/request-context";
import { connectionState, updateConnectionState } from "./connection-state";
import { clearBrowserQueryPersistence } from "./persistence";

export interface ApiClientOptions {
  readonly baseUrl?: string;
  readonly fetch?: typeof globalThis.fetch;
  readonly onAuthenticationFailure?: () => void;
  readonly operationId?: string | null;
  readonly contextEpoch?: number;
  readonly connectionEpoch?: number | null;
}

function defaultAuthenticationFailure(): void {
  if (typeof globalThis.dispatchEvent === "function") {
    globalThis.dispatchEvent(new Event("cockpit-authentication-required"));
  }
}

function defaultBaseUrl(): string {
  const configured = (import.meta as { env?: { VITE_API_BASE?: string } }).env?.VITE_API_BASE;
  return typeof configured === "string" ? configured.replace(/\/+$/, "") : "";
}

/**
 * The single HTTP client for the OC App human API. Every path is a full
 * `/v1/...` (or `/health/...`) path; `baseUrl` is empty for the same-origin
 * web build. A native host may inject a `fetch` that proxies the request
 * (for example through the Electron main process) via `configure`.
 */
export class ApiClient {
  private baseUrl: string;
  private fetcher: typeof globalThis.fetch;
  private onAuthenticationFailure: () => void;
  private readonly operationId: string | null | undefined;
  private readonly contextEpoch: number | undefined;
  private readonly connectionEpoch: number | null | undefined;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = options.baseUrl ?? defaultBaseUrl();
    this.fetcher = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
    this.onAuthenticationFailure = options.onAuthenticationFailure ?? defaultAuthenticationFailure;
    this.operationId = options.operationId;
    this.contextEpoch = options.contextEpoch;
    this.connectionEpoch = options.connectionEpoch;
  }

  configure(options: ApiClientOptions): void {
    if (options.baseUrl !== undefined) this.baseUrl = options.baseUrl;
    if (options.fetch) this.fetcher = options.fetch;
    if (options.onAuthenticationFailure) this.onAuthenticationFailure = options.onAuthenticationFailure;
  }

  /** Carry an action across awaits without borrowing another action's context. */
  forOperation(operationId: string | null = currentOperationId()): ApiClient {
    if (operationId !== null && !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(operationId)) {
      throw new TypeError("操作号无效。");
    }
    return new ApiClient({ baseUrl: this.baseUrl, fetch: this.fetcher, onAuthenticationFailure: this.onAuthenticationFailure, operationId, contextEpoch: requestEpoch(), connectionEpoch: requestConnectionEpoch() });
  }

  private async send(path: string, init: RequestInit, accept: string): Promise<Response> {
    const epoch = this.contextEpoch ?? requestEpoch();
    if (epoch !== requestEpoch()) throw changedRequestError();
    const connectionEpoch = this.connectionEpoch === undefined ? requestConnectionEpoch() : this.connectionEpoch;
    if (connectionEpoch !== requestConnectionEpoch()) throw changedRequestError();
    if (!["GET", "HEAD"].includes((init.method ?? "GET").toUpperCase())
        && (!connectionState().identityVerified || !connectionState().compatible)) {
      throw changedRequestError();
    }
    const principal = path.split("?", 1)[0] === "/v1/me" ? nextPrincipalRequest() : null;
    const operationId = this.operationId === undefined ? currentOperationId() : this.operationId;
    const requestId = diagnosticId();
    const started = performance.now();
    const headers = new Headers(init.headers);
    headers.set("accept", accept);
    headers.set("x-request-id", requestId);
    const content = { method: (init.method ?? "GET").toUpperCase(), path, requestId };
    let response: Response;
    try {
      const request: DiagnosticRequestInit = {
        credentials: "same-origin",
        ...init,
        headers,
        diagnosticOperationId: operationId,
        diagnosticConnectionEpoch: connectionEpoch,
      };
      response = await this.fetcher(`${this.baseUrl}${path}`, request);
    } catch (error) {
      if (!init.signal?.aborted) updateConnectionState({ network: "offline" });
      recordDiagnostic("request", { event: "request-failed", ...content, status: 0, durationMs: Math.round(performance.now() - started) }, operationId);
      throw new CockpitApiError(0, "network", error instanceof Error ? error.message : "网络请求失败", true);
    }
    if (!response.headers.has("x-oc-local-error")) {
      updateConnectionState({ network: typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "online" });
    }
    recordDiagnostic("request", { event: response.ok ? "request" : "request-failed", ...content, status: response.status, durationMs: Math.round(performance.now() - started) }, operationId);
    if (principal !== null && principal !== latestPrincipalRequest()) throw changedRequestError();
    if (epoch !== requestEpoch()) {
      const current = principal !== null && response.ok
        ? await response.clone().json() as PrincipalProbe : null;
      if (!current?.principal?.id || current.principal.id !== requestAccount()) {
        recordDiagnostic("error", { event: "scope-changed", requestId }, operationId);
        throw changedRequestError();
      }
    }
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) this.onAuthenticationFailure();
      const failure = await response.json().catch(() => null) as { detail?: unknown; error?: unknown } | null;
      const detail = typeof failure?.detail === "string" ? failure.detail.slice(0, 1000)
        : typeof failure?.error === "string" ? failure.error.slice(0, 1000) : "";
      throw new CockpitApiError(
        response.status,
        apiErrorKind(response.status),
        detail || `${path} 返回 HTTP ${response.status}`,
        response.status === 408 || response.status === 429 || response.status >= 500,
      );
    }
    return response;
  }

  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await this.send(path, init, "application/json");
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  /** A binary download (for example the space export zip), with the same error handling as `request`. */
  async bytes(path: string, signal?: AbortSignal): Promise<Uint8Array> {
    const response = await this.send(path, signal ? { signal } : {}, "application/zip, application/octet-stream, */*");
    return new Uint8Array(await response.arrayBuffer());
  }

  get<T>(path: string, signal?: AbortSignal): Promise<T> {
    return this.request<T>(path, signal ? { signal } : {});
  }

  mutate<TBody, TResult>(method: "POST" | "PUT" | "PATCH" | "DELETE", path: string, body: TBody): Promise<MutationReceipt<TResult>> {
    return this.request<MutationReceipt<TResult>>(path, {
      method,
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
  }
}

export const apiClient = new ApiClient();

export interface HealthProbe {
  ok?: boolean;
  facade?: string;
  service?: string;
}

export interface PrincipalProbe {
  login_required: boolean;
  authed: boolean;
  user: string | null;
  principal: {
    kind: string;
    id: string;
    identity?: { email: string; display_name: string } | null;
    permissions?: string[];
    permission_revision?: number;
    access_revision?: number;
  } | null;
  bypass?: boolean;
  login_url?: string | null;
}

export const probeApi = {
  health: (signal?: AbortSignal) => apiClient.get<HealthProbe>("/health/live", signal),
  principal: (signal?: AbortSignal) => apiClient.get<PrincipalProbe>("/v1/me", signal),
};

export const admissionApi = {
  /** Browser sign-in URL (used for links); navigation goes through `signIn`. */
  loginUrl: (returnTo: string) => browserLoginUrl(returnTo),
  signIn: (returnTo: string) => { getAuthNavigator().signIn(returnTo); },
  logout: () => {
    const operation = currentOperationId();
    if (connectionState().transitioning) {
      recordDiagnostic("error", { event: "scope-changed" }, operation);
      return;
    }
    void clearBrowserQueryPersistence().then((proceed) => {
      if (proceed) withOperation(operation, () => getAuthNavigator().signOut());
    });
  },
};

export interface DeviceAuthorization {
  readonly ok: true;
  readonly user_code: string;
  readonly agent: "pi" | "codex" | "claude" | "mcp" | "autopilot";
  readonly machine_ref: string;
  readonly machine_label: string;
  readonly expires_at: string;
  readonly state: "pending" | "approved";
}

export interface ApprovedDeviceAuthorization extends DeviceAuthorization {
  readonly authorization_code: string;
}

export const deviceAuthorizationApi = {
  get: (code: string, signal?: AbortSignal) =>
    apiClient.get<DeviceAuthorization>(`/v1/account/device-authorizations/${encodeURIComponent(code)}`, signal),
  approve: (code: string) => apiClient.request<ApprovedDeviceAuthorization>(
    `/v1/account/device-authorizations/${encodeURIComponent(code)}`,
    { method: "POST", headers: { "content-type": "application/json" }, body: "{}" },
  ),
};
