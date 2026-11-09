/**
 * Test-only Instance seeding.
 *
 * Production ownership comes exclusively from the claim flow; the former
 * `HomeService.ensureConfiguredInstance` bootstrap path was removed from the
 * official plane. Tests still need an owned Instance without replaying the
 * full registration ceremony, so they write one directly into the repository.
 */
import { publicKeyThumbprint } from "../dist/src/home/activation.js";
import { DEFAULT_COMPONENTS } from "../dist/src/home/catalog.js";
import { normalizeCockpitLocation } from "../dist/src/home/handoff.js";

export function seedInstance(repository, accountId, configured, clock = Date.now) {
  const publicKeyPem = configured.publicKeyPem ?? null;
  const thumbprint = configured.publicKeyThumbprint ?? null;
  if ((publicKeyPem === null) !== (thumbprint === null)
      || (publicKeyPem !== null && publicKeyThumbprint(publicKeyPem) !== thumbprint)) {
    throw new Error("seeded Instance public key does not match its thumbprint");
  }
  const now = new Date(clock()).toISOString();
  repository.update((state) => {
    if (!state.accounts.some((account) => account.id === accountId)) throw new Error("official Account not found");
    const hasPrimary = state.instances.some((instance) => instance.ownerAccountId === accountId && instance.primary);
    state.instances.push({
      id: configured.id,
      ownerAccountId: accountId,
      name: configured.name,
      placement: configured.placement,
      status: "ready",
      statusReason: "healthy",
      cockpitPath: normalizeCockpitLocation(configured.cockpitPath),
      version: configured.version,
      lastSeenAt: now,
      planId: "free",
      activationStatus: "free",
      publicKeyPem,
      publicKeyThumbprint: thumbprint,
      enabledComponents: DEFAULT_COMPONENTS,
      componentsRevision: 1,
      activationRequestDigests: [],
      primary: !hasPrimary,
      createdAt: now,
      updatedAt: now,
    });
  });
}
