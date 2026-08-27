/** Panel adapter for the Account domain exposed by the single OC App facade. */
export class AccountApiUnreachable extends Error {
  constructor(readonly detail: string) {
    super(`account api unreachable: ${detail}`);
    this.name = "AccountApiUnreachable";
  }
}

/** A reachable Account facade rejected the request with a business/HTTP error. */
export class AccountApiError extends Error {
  constructor(readonly status: number, readonly code: string) {
    super(`account api ${status}: ${code}`);
    this.name = "AccountApiError";
  }
}

export interface AccountApiOptions { url: string; timeoutMs: number; }

export function accountApiOptions(env: NodeJS.ProcessEnv = process.env): AccountApiOptions {
  return {
    url: (env.OC_APP_BASE_URL ?? "").replace(/\/+$/, ""),
    timeoutMs: Number(env.OC_ACCOUNT_API_TIMEOUT_MS ?? 10_000),
  };
}

export async function accountRequest(
  path: string,
  method: "GET" | "POST" | "DELETE",
  options: AccountApiOptions,
  body?: Record<string, unknown>,
  bearer?: string | null,
): Promise<Record<string, unknown>> {
  if (!options.url) throw new AccountApiUnreachable("OC_APP_BASE_URL 未配置");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs);
  try {
    const response = await fetch(`${options.url}${path}`, {
      method,
      signal: controller.signal,
      headers: {
        accept: "application/json",
        ...(bearer ? { authorization: `Bearer ${bearer}` } : {}),
        ...(body ? { "content-type": "application/json" } : {}),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    const value: unknown = await response.json().catch(() => ({}));
    if (!response.ok) {
      const message = value && typeof value === "object" && "error" in value
        ? String((value as { error: unknown }).error)
        : `upstream ${response.status}`;
      throw new AccountApiError(response.status, message);
    }
    return value != null && typeof value === "object" && !Array.isArray(value)
      ? value as Record<string, unknown>
      : {};
  } catch (error) {
    if ((error as Error)?.name === "AbortError" || (error as Error)?.name === "TypeError") {
      throw new AccountApiUnreachable((error as Error)?.name === "AbortError" ? "timeout" : "connect failed");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
