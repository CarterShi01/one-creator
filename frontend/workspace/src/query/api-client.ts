import { CockpitApiError, apiErrorKind, type MutationReceipt } from "@frontend/frontend-core";
import { browserLoginUrl, getAuthNavigator } from "../platform/auth";

export interface ApiClientOptions {
  readonly baseUrl?: string;
  readonly fetch?: typeof globalThis.fetch;
  readonly onAuthenticationFailure?: () => void;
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

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = options.baseUrl ?? defaultBaseUrl();
    this.fetcher = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
    this.onAuthenticationFailure = options.onAuthenticationFailure ?? defaultAuthenticationFailure;
  }

  configure(options: ApiClientOptions): void {
    if (options.baseUrl !== undefined) this.baseUrl = options.baseUrl;
    if (options.fetch) this.fetcher = options.fetch;
    if (options.onAuthenticationFailure) this.onAuthenticationFailure = options.onAuthenticationFailure;
  }

  private async send(path: string, init: RequestInit, accept: string): Promise<Response> {
    let response: Response;
    try {
      response = await this.fetcher(`${this.baseUrl}${path}`, {
        credentials: "same-origin",
        ...init,
        headers: { accept, ...init.headers },
      });
    } catch (error) {
      throw new CockpitApiError(0, "network", error instanceof Error ? error.message : "网络请求失败", true);
    }
    if (!response.ok) {
      if (response.status === 401) this.onAuthenticationFailure();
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
  logout: () => { getAuthNavigator().signOut(); },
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
