import { createHash, randomBytes } from "node:crypto";
import type {
  HomeActivationView,
  HomeCheckoutView,
  HomePlanId,
} from "../../../contract/home.js";
import { capabilitiesFor, CATALOG_VERSION, homeCatalog } from "./catalog.js";
import type { ActivationSigner } from "./activation.js";
import type {
  HomeRepository,
  OfficialActivationRecord,
  OfficialCheckoutRecord,
  OfficialInstanceRecord,
} from "./repository.js";

export class HomeDomainError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

export interface CreatePreviewCheckout {
  readonly instanceId: string;
  readonly targetPlanId: HomePlanId;
  readonly catalogVersion: number;
  readonly idempotencyKey: string;
  readonly returnTo: string;
  readonly simulation?: "success" | "failure" | "delayed";
}

function nowIso(clock: () => number): string {
  return new Date(clock()).toISOString();
}

function checkoutView(checkout: OfficialCheckoutRecord, instance: OfficialInstanceRecord): HomeCheckoutView {
  return {
    id: checkout.id,
    instance_id: checkout.instanceId,
    instance_name: instance.name,
    target_plan_id: checkout.targetPlanId,
    catalog_version: checkout.catalogVersion,
    currency: checkout.currency,
    amount_minor: checkout.amountMinor,
    interval: checkout.interval,
    status: checkout.status,
    status_reason: checkout.statusReason,
    preview: true,
    created_at: checkout.createdAt,
    updated_at: checkout.updatedAt,
  };
}

function requireSafeReturnPath(path: string): string {
  if (!path.startsWith("/") || path.startsWith("//") || path.length > 2_048) {
    throw new HomeDomainError(400, "invalid_return_path", "Return path must stay on this product origin.");
  }
  return path;
}

export class PreviewBillingService {
  constructor(
    private readonly repository: HomeRepository,
    private readonly signer: ActivationSigner,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) {}

  create(accountId: string, request: CreatePreviewCheckout): HomeCheckoutView {
    if (!request.idempotencyKey || request.idempotencyKey.length < 16 || request.idempotencyKey.length > 256) {
      throw new HomeDomainError(400, "invalid_idempotency_key", "A bounded idempotency key is required.");
    }
    if (request.catalogVersion !== CATALOG_VERSION) {
      throw new HomeDomainError(409, "catalog_changed", "The Plan catalog changed. Review the current offer.");
    }
    const catalogPlan = homeCatalog().plans.find((plan) => plan.id === request.targetPlanId);
    if (!catalogPlan || !catalogPlan.self_serve || !catalogPlan.billing || request.targetPlanId === "free") {
      throw new HomeDomainError(422, "plan_not_self_serve", "This Plan is not available through self-service checkout.");
    }
    const billing = catalogPlan.billing;
    const returnTo = requireSafeReturnPath(request.returnTo);
    const simulation = request.simulation ?? "success";
    if (!new Set(["success", "failure", "delayed"]).has(simulation)) {
      throw new HomeDomainError(400, "invalid_simulation", "Unknown preview payment simulation.");
    }
    const idempotencyDigest = createHash("sha256")
      .update(`${accountId}\n${request.idempotencyKey}`, "utf8").digest("hex");
    const now = nowIso(this.clock);
    return this.repository.update((state) => {
      const instance = state.instances.find((item) => item.id === request.instanceId);
      if (!instance || instance.ownerAccountId !== accountId) {
        throw new HomeDomainError(404, "instance_not_found", "Instance was not found for this Account.");
      }
      if (!instance.publicKeyPem || !instance.publicKeyThumbprint) {
        throw new HomeDomainError(409, "instance_not_paired", "Pair this Instance before activating a paid Plan.");
      }
      const existing = state.checkouts.find((item) => item.idempotencyDigest === idempotencyDigest);
      if (existing) {
        if (existing.instanceId !== request.instanceId || existing.targetPlanId !== request.targetPlanId
            || existing.catalogVersion !== request.catalogVersion || existing.returnTo !== returnTo
            || existing.simulation !== simulation) {
          throw new HomeDomainError(409, "idempotency_conflict", "That checkout key was already used differently.");
        }
        return checkoutView(existing, instance);
      }
      const checkout: OfficialCheckoutRecord = {
        id: `co_${this.random(18).toString("base64url")}`,
        accountId,
        instanceId: request.instanceId,
        targetPlanId: request.targetPlanId,
        catalogVersion: request.catalogVersion,
        currency: billing.currency,
        amountMinor: billing.amount_minor,
        interval: billing.interval,
        status: "pending",
        statusReason: "awaiting_preview_confirmation",
        simulation,
        idempotencyDigest,
        returnTo,
        eventId: null,
        activationLeaseId: null,
        createdAt: now,
        updatedAt: now,
      };
      state.checkouts.push(checkout);
      return checkoutView(checkout, instance);
    });
  }

  get(accountId: string, checkoutId: string): HomeCheckoutView {
    const state = this.repository.read();
    const checkout = state.checkouts.find((item) => item.id === checkoutId && item.accountId === accountId);
    const instance = checkout
      ? state.instances.find((item) => item.id === checkout.instanceId && item.ownerAccountId === accountId)
      : null;
    if (!checkout || !instance) {
      throw new HomeDomainError(404, "checkout_not_found", "Checkout was not found for this Account.");
    }
    return checkoutView(checkout, instance);
  }

  complete(accountId: string, checkoutId: string): HomeCheckoutView {
    const now = nowIso(this.clock);
    return this.repository.update((state) => {
      const index = state.checkouts.findIndex((item) => item.id === checkoutId && item.accountId === accountId);
      if (index < 0) throw new HomeDomainError(404, "checkout_not_found", "Checkout was not found for this Account.");
      const checkout = state.checkouts[index]!;
      const instanceIndex = state.instances.findIndex((item) => (
        item.id === checkout.instanceId && item.ownerAccountId === accountId
      ));
      if (instanceIndex < 0) throw new HomeDomainError(404, "instance_not_found", "Instance was not found for this Account.");
      const instance = state.instances[instanceIndex]!;
      if (checkout.status === "completed") return checkoutView(checkout, instance);
      if (checkout.status !== "pending") {
        throw new HomeDomainError(409, "checkout_not_pending", "Only a pending checkout can be completed.");
      }
      if (checkout.simulation === "delayed" && checkout.statusReason !== "preview_provider_processing") {
        const delayed = { ...checkout, statusReason: "preview_provider_processing", updatedAt: now };
        state.checkouts[index] = delayed;
        return checkoutView(delayed, instance);
      }
      if (checkout.simulation === "failure") {
        const failed: OfficialCheckoutRecord = {
          ...checkout, status: "failed", statusReason: "preview_payment_failed", updatedAt: now,
        };
        state.checkouts[index] = failed;
        return checkoutView(failed, instance);
      }
      const plan = homeCatalog().plans.find((item) => item.id === checkout.targetPlanId);
      if (checkout.catalogVersion !== CATALOG_VERSION || !plan?.billing
          || plan.billing.currency !== checkout.currency || plan.billing.amount_minor !== checkout.amountMinor
          || plan.billing.interval !== checkout.interval) {
        throw new HomeDomainError(409, "catalog_changed", "The Plan catalog changed. Start a new checkout.");
      }
      if (!instance.publicKeyPem || !instance.publicKeyThumbprint) {
        throw new HomeDomainError(409, "instance_not_paired", "Pair this Instance before activating a paid Plan.");
      }
      const issued = this.signer.issue({
        accountId,
        instanceId: instance.id,
        publicKeyThumbprint: instance.publicKeyThumbprint,
        planId: checkout.targetPlanId as Exclude<HomePlanId, "free">,
        catalogVersion: checkout.catalogVersion,
        capabilities: capabilitiesFor(checkout.targetPlanId),
      });
      const eventId = `bevt_${this.random(18).toString("base64url")}`;
      const providerEventId = `preview_${createHash("sha256").update(checkout.id).digest("hex").slice(0, 32)}`;
      const activation: OfficialActivationRecord = {
        leaseId: issued.payload.lease_id,
        accountId,
        instanceId: instance.id,
        planId: checkout.targetPlanId,
        catalogVersion: checkout.catalogVersion,
        keyId: issued.payload.key_id,
        publicKeyThumbprint: issued.payload.public_key_thumbprint,
        token: issued.token,
        issuedAt: issued.payload.issued_at,
        notBefore: issued.payload.not_before,
        expiresAt: issued.payload.expires_at,
        offlineGraceUntil: issued.payload.offline_grace_until,
      };
      state.billingEvents.push({
        id: eventId,
        provider: "preview",
        providerEventId,
        type: "checkout.completed",
        checkoutId: checkout.id,
        accountId,
        instanceId: instance.id,
        targetPlanId: checkout.targetPlanId,
        catalogVersion: checkout.catalogVersion,
        occurredAt: now,
        consumedAt: now,
      });
      state.activations.push(activation);
      const completed: OfficialCheckoutRecord = {
        ...checkout,
        status: "completed",
        statusReason: "preview_purchase_completed",
        eventId,
        activationLeaseId: activation.leaseId,
        updatedAt: now,
      };
      const activeInstance: OfficialInstanceRecord = {
        ...instance,
        planId: checkout.targetPlanId,
        activationStatus: "ready",
        updatedAt: now,
      };
      state.checkouts[index] = completed;
      state.instances[instanceIndex] = activeInstance;
      return checkoutView(completed, activeInstance);
    });
  }

  cancel(accountId: string, checkoutId: string): HomeCheckoutView {
    const now = nowIso(this.clock);
    return this.repository.update((state) => {
      const index = state.checkouts.findIndex((item) => item.id === checkoutId && item.accountId === accountId);
      if (index < 0) throw new HomeDomainError(404, "checkout_not_found", "Checkout was not found for this Account.");
      const checkout = state.checkouts[index]!;
      const instance = state.instances.find((item) => item.id === checkout.instanceId)!;
      if (checkout.status === "cancelled") return checkoutView(checkout, instance);
      if (checkout.status !== "pending") {
        throw new HomeDomainError(409, "checkout_not_pending", "Only a pending checkout can be cancelled.");
      }
      const cancelled: OfficialCheckoutRecord = {
        ...checkout, status: "cancelled", statusReason: "cancelled_by_account", updatedAt: now,
      };
      state.checkouts[index] = cancelled;
      return checkoutView(cancelled, instance);
    });
  }

  activation(accountId: string, instanceId: string): HomeActivationView {
    const state = this.repository.read();
    const instance = state.instances.find((item) => item.id === instanceId && item.ownerAccountId === accountId);
    if (!instance) throw new HomeDomainError(404, "instance_not_found", "Instance was not found for this Account.");
    const activation = [...state.activations]
      .filter((item) => item.instanceId === instanceId && item.accountId === accountId)
      .sort((left, right) => Date.parse(right.issuedAt) - Date.parse(left.issuedAt))[0];
    return {
      instance_id: instance.id,
      plan_id: instance.planId,
      status: instance.activationStatus,
      key_id: activation?.keyId ?? null,
      issued_at: activation?.issuedAt ?? null,
      expires_at: activation?.expiresAt ?? null,
      offline_grace_until: activation?.offlineGraceUntil ?? null,
    };
  }
}

