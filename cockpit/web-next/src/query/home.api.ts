import type { HomeCatalogView, HomeCheckoutView, HomeClaimPreview, HomePlanId, HomeView } from "@oc/contract/home";

export type HomeSessionView =
  | { readonly kind: "ready"; readonly home: HomeView }
  | { readonly kind: "anonymous"; readonly loginUrl: string | null };

async function json(response: Response): Promise<Record<string, unknown>> {
  return response.json().catch(() => ({})) as Promise<Record<string, unknown>>;
}

async function checkoutJson(response: Response): Promise<HomeCheckoutView> {
  const body = await json(response);
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Checkout returned HTTP ${response.status}.`);
  }
  return body as unknown as HomeCheckoutView;
}

async function claimJson(response: Response): Promise<HomeClaimPreview> {
  const body = await json(response);
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "This Instance claim is no longer available.");
  }
  return body as unknown as HomeClaimPreview;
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

  async createCheckout(input: {
    readonly instanceId: string;
    readonly targetPlanId: HomePlanId;
    readonly catalogVersion: number;
    readonly idempotencyKey: string;
    readonly returnTo: string;
    readonly simulation?: "success" | "failure" | "delayed";
  }): Promise<HomeCheckoutView> {
    return checkoutJson(await fetch("/api/home/checkouts", {
      method: "POST",
      credentials: "same-origin",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify({
        instance_id: input.instanceId,
        target_plan_id: input.targetPlanId,
        catalog_version: input.catalogVersion,
        idempotency_key: input.idempotencyKey,
        return_to: input.returnTo,
        ...(input.simulation ? { simulation: input.simulation } : {}),
      }),
    }));
  },

  async completePreviewCheckout(checkoutId: string): Promise<HomeCheckoutView> {
    return checkoutJson(await fetch(`/api/home/checkouts/${encodeURIComponent(checkoutId)}/complete-preview`, {
      method: "POST",
      credentials: "same-origin",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: "{}",
    }));
  },

  async cancelCheckout(checkoutId: string): Promise<HomeCheckoutView> {
    return checkoutJson(await fetch(`/api/home/checkouts/${encodeURIComponent(checkoutId)}/cancel`, {
      method: "POST",
      credentials: "same-origin",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: "{}",
    }));
  },

  async previewClaim(code: string): Promise<HomeClaimPreview> {
    return claimJson(await fetch("/api/home/claims/preview", {
      method: "POST",
      credentials: "same-origin",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify({ code }),
    }));
  },

  async acceptClaim(code: string): Promise<HomeClaimPreview> {
    return claimJson(await fetch("/api/home/claims/accept", {
      method: "POST",
      credentials: "same-origin",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify({ code }),
    }));
  },
};
