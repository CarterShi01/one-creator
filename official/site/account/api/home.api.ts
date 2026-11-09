/** Official Home API client (same-origin `/api/home*` on the official identity service). */
import type { HomeCatalogView, HomeCheckoutView, HomeClaimPreview, HomeComponentId, HomeInstallOptionsView, HomeInstanceView, HomePlanId, HomeView } from "@oc/contract/home";

export type HomeSessionView =
  | { readonly kind: "ready"; readonly home: HomeView }
  | { readonly kind: "anonymous"; readonly loginUrl: string | null };

async function json(response: Response): Promise<Record<string, unknown>> {
  return response.json().catch(() => ({})) as Promise<Record<string, unknown>>;
}

class HomeApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message);
  }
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
    throw new Error(typeof body.detail === "string" ? body.detail : "This Workspace claim is no longer available.");
  }
  return body as unknown as HomeClaimPreview;
}

async function instanceJson(response: Response): Promise<HomeInstanceView> {
  const body = await json(response);
  if (!response.ok) {
    throw new HomeApiError(
      response.status,
      typeof body.error === "string" ? body.error : "home_request_failed",
      typeof body.detail === "string" ? body.detail : "Component settings could not be saved.",
    );
  }
  return body as unknown as HomeInstanceView;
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
        ? "Official Account settings are not enabled on this release."
        : `Account settings returned HTTP ${response.status}.`,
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

  async installOptions(signal?: AbortSignal): Promise<HomeInstallOptionsView> {
    const response = await fetch("/api/home/install-options", {
      credentials: "same-origin",
      headers: { accept: "application/json" },
      ...(signal ? { signal } : {}),
    });
    if (!response.ok) throw new Error(`Installation options returned HTTP ${response.status}.`);
    return response.json() as Promise<HomeInstallOptionsView>;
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

  async updateComponents(input: {
    readonly instanceId: string;
    readonly expectedRevision: number;
    readonly enabledComponents: readonly HomeComponentId[];
  }): Promise<HomeInstanceView> {
    return instanceJson(await fetch(`/api/home/instances/${encodeURIComponent(input.instanceId)}/components`, {
      method: "POST",
      credentials: "same-origin",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify({
        expected_revision: input.expectedRevision,
        enabled_components: input.enabledComponents,
      }),
    }));
  },
};
