import { CockpitApiError, apiErrorKind, type MutationReceipt } from "@cockpit/frontend-core";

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

export class ApiClient {
  private readonly baseUrl: string;
  private readonly fetcher: typeof globalThis.fetch;
  private readonly onAuthenticationFailure: () => void;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = options.baseUrl ?? import.meta.env.VITE_API_BASE ?? "/api";
    this.fetcher = options.fetch ?? globalThis.fetch.bind(globalThis);
    this.onAuthenticationFailure = options.onAuthenticationFailure ?? defaultAuthenticationFailure;
  }

  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    let response: Response;
    try {
      response = await this.fetcher(`${this.baseUrl}${path}`, {
        credentials: "same-origin",
        ...init,
        headers: { accept: "application/json", ...init.headers },
      });
    } catch (error) {
      throw new CockpitApiError(0, "network", error instanceof Error ? error.message : "网络请求失败", true);
    }
    if (!response.ok) {
      if (response.status === 401) this.onAuthenticationFailure();
      const failure = await response.json().catch(() => null) as { detail?: unknown } | null;
      const detail = typeof failure?.detail === "string" ? failure.detail.slice(0, 1000) : "";
      throw new CockpitApiError(
        response.status,
        apiErrorKind(response.status),
        detail || `${path} 返回 HTTP ${response.status}`,
        response.status === 408 || response.status === 429 || response.status >= 500,
      );
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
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
}

export interface PrincipalProbe {
  login_required: boolean;
  authed: boolean;
  user: string | null;
  principal: { kind: string; id: string; permissions?: string[]; permission_revision?: number; access_revision?: number } | null;
  bypass?: boolean;
}

export interface AdmissionResult {
  ok: true;
  user: string | null;
  principal: NonNullable<PrincipalProbe["principal"]>;
}

export const probeApi = {
  health: (signal?: AbortSignal) => apiClient.get<HealthProbe>("/health", signal),
  principal: (signal?: AbortSignal) => apiClient.get<PrincipalProbe>("/me", signal),
};

export const admissionApi = {
  login: (user: string, password: string) => apiClient.request<AdmissionResult>("/login", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ user, password }),
  }),
  activate: (code: string, password: string) => apiClient.request<AdmissionResult>("/activate", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code, password }),
  }),
  requestPasswordReset: (userId: string) => apiClient.request<{ ok: true; accepted: true }>("/password-reset/request", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ user_id: userId }),
  }),
  resetPassword: (code: string, password: string) => apiClient.request<AdmissionResult>("/password-reset", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code, password }),
  }),
  bootstrapStatus: (code: string) => apiClient.request<{ ok: true; state: "available" | "closed" }>("/bootstrap/status", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code }),
  }),
  bootstrapOwner: (code: string, userId: string, displayName: string, password: string) => apiClient.request<AdmissionResult>("/bootstrap", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code, user_id: userId, display_name: displayName, password }),
  }),
  logout: () => apiClient.request<{ ok: true }>("/logout", { method: "POST" }),
};

export interface DeviceAuthorization {
  readonly ok: true;
  readonly user_code: string;
  readonly agent: "pi" | "codex" | "claude";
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
    apiClient.get<DeviceAuthorization>(`/device-authorizations/${encodeURIComponent(code)}`, signal),
  approve: (code: string) => apiClient.request<ApprovedDeviceAuthorization>(
    `/device-authorizations/${encodeURIComponent(code)}`,
    { method: "POST", headers: { "content-type": "application/json" }, body: "{}" },
  ),
};
