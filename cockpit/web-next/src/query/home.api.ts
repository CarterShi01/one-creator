import type { HomeCatalogView, HomeView } from "@oc/contract/home";

export type HomeSessionView =
  | { readonly kind: "ready"; readonly home: HomeView }
  | { readonly kind: "anonymous"; readonly loginUrl: string | null };

async function json(response: Response): Promise<Record<string, unknown>> {
  return response.json().catch(() => ({})) as Promise<Record<string, unknown>>;
}

export const homeApi = {
  async current(signal?: AbortSignal): Promise<HomeSessionView> {
    const response = await fetch("/api/home", {
      credentials: "same-origin",
      headers: { accept: "application/json" },
      ...(signal ? { signal } : {}),
    });
    const body = await json(response);
    if (response.status === 401) {
      return {
        kind: "anonymous",
        loginUrl: typeof body.login_url === "string" ? body.login_url : null,
      };
    }
    if (!response.ok) throw new Error(
      response.status === 404
        ? "Official Home is not enabled on this release."
        : `Official Home returned HTTP ${response.status}.`,
    );
    return { kind: "ready", home: body as unknown as HomeView };
  },

  async catalog(signal?: AbortSignal): Promise<HomeCatalogView> {
    const response = await fetch("/api/home/catalog", {
      credentials: "same-origin",
      headers: { accept: "application/json" },
      ...(signal ? { signal } : {}),
    });
    if (!response.ok) throw new Error(`Plan catalog returned HTTP ${response.status}.`);
    return response.json() as Promise<HomeCatalogView>;
  },
};
