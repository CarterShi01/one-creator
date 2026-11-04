import { createHash, randomBytes } from "node:crypto";
import {
  HOME_API_SCHEMA,
  type HomeComponentId,
  type HomeAccountView,
  type HomeInstanceView,
  type HomePlacement,
  type HomeView,
} from "../../../contract/home.js";
import { CATALOG_VERSION, COMPONENT_IDS, DEFAULT_COMPONENTS } from "./catalog.js";
import { publicKeyThumbprint } from "./activation.js";
import { HomeDomainError } from "./errors.js";
import { normalizeCockpitLocation } from "./handoff.js";
import type {
  HomeRepository,
  OfficialAccountRecord,
  OfficialInstanceRecord,
} from "./repository.js";

const INSTANCE_OFFLINE_AFTER_MS = 5 * 60 * 1_000;

export interface OfficialIdentity {
  readonly issuer: string;
  readonly subject: string;
  readonly email: string;
  readonly displayName: string;
}

export interface HomeSessionResult {
  readonly token: string;
  readonly account: HomeAccountView;
}

export interface CockpitLaunch {
  readonly cockpitPath: string;
  readonly identity: OfficialIdentity;
}

export interface ConfiguredInstance {
  readonly id: string;
  readonly name: string;
  readonly placement: HomePlacement;
  readonly cockpitPath: string;
  readonly version: string | null;
  readonly publicKeyPem?: string | null;
  readonly publicKeyThumbprint?: string | null;
}

function digest(token: string): string {
  return createHash("sha256").update(token, "utf8").digest("hex");
}

function timestamp(clock: () => number): string {
  return new Date(clock()).toISOString();
}

function accountView(account: OfficialAccountRecord): HomeAccountView {
  return {
    id: account.id,
    email: account.email,
    display_name: account.displayName,
  };
}

function instanceView(instance: OfficialInstanceRecord, observedAt?: number): HomeInstanceView {
  const signalExpired = observedAt !== undefined
    && instance.status === "ready"
    && instance.publicKeyThumbprint !== null
    && instance.lastSeenAt !== null
    && observedAt - Date.parse(instance.lastSeenAt) > INSTANCE_OFFLINE_AFTER_MS;
  return {
    id: instance.id,
    name: instance.name,
    placement: instance.placement,
    status: signalExpired ? "offline" : instance.status,
    status_reason: signalExpired ? "instance_signal_timeout" : instance.statusReason,
    cockpit_path: instance.cockpitPath,
    version: instance.version,
    last_seen_at: instance.lastSeenAt,
    plan_id: instance.planId,
    activation_status: instance.activationStatus,
    enabled_components: instance.enabledComponents,
    components_revision: instance.componentsRevision,
    primary: instance.primary,
  };
}

function requireIdentity(identity: OfficialIdentity): OfficialIdentity {
  const issuer = identity.issuer.replace(/\/+$/, "");
  const email = identity.email.trim().toLowerCase();
  if (!issuer.startsWith("https://") || !identity.subject || identity.subject.length > 256
      || !email.includes("@") || email.length > 320 || identity.displayName.length > 80) {
    throw new Error("invalid verified identity");
  }
  return { ...identity, issuer, email, displayName: identity.displayName.trim() };
}

export class HomeService {
  constructor(
    private readonly repository: HomeRepository,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) {}

  signIn(identityInput: OfficialIdentity, ttlSec: number): HomeSessionResult {
    const identity = requireIdentity(identityInput);
    if (!Number.isSafeInteger(ttlSec) || ttlSec < 60 || ttlSec > 31 * 24 * 3600) {
      throw new Error("invalid official session lifetime");
    }
    const token = `home1.${this.random(32).toString("base64url")}`;
    const now = timestamp(this.clock);
    let account: OfficialAccountRecord | null = null;
    this.repository.update((state) => {
      state.sessions = state.sessions.filter((session) => Date.parse(session.expiresAt) > this.clock());
      const byIdentity = state.accounts.find((candidate) => (
        candidate.issuer === identity.issuer && candidate.subject === identity.subject
      ));
      const byEmail = state.accounts.find((candidate) => candidate.email === identity.email);
      if (byEmail && byEmail.id !== byIdentity?.id) throw new Error("verified email belongs to another Account");
      if (byIdentity) {
        account = {
          ...byIdentity,
          email: identity.email,
          displayName: identity.displayName,
          updatedAt: now,
        };
        state.accounts = state.accounts.map((candidate) => candidate.id === byIdentity.id ? account! : candidate);
      } else {
        account = {
          id: `acct_${this.random(12).toString("base64url")}`,
          issuer: identity.issuer,
          subject: identity.subject,
          email: identity.email,
          displayName: identity.displayName,
          createdAt: now,
          updatedAt: now,
        };
        state.accounts.push(account);
      }
      state.sessions.push({
        digest: digest(token),
        accountId: account!.id,
        createdAt: now,
        expiresAt: new Date(this.clock() + ttlSec * 1_000).toISOString(),
      });
    });
    if (!account) throw new Error("official Account was not persisted");
    return { token, account: accountView(account) };
  }

  authenticate(token: string | null): HomeAccountView | null {
    if (!token?.startsWith("home1.")) return null;
    const state = this.repository.read();
    const session = state.sessions.find((candidate) => candidate.digest === digest(token));
    if (!session || Date.parse(session.expiresAt) <= this.clock()) return null;
    const account = state.accounts.find((candidate) => candidate.id === session.accountId);
    return account ? accountView(account) : null;
  }

  cockpitLaunch(accountId: string, instanceId: string): CockpitLaunch {
    const state = this.repository.read();
    const account = state.accounts.find((candidate) => candidate.id === accountId);
    const instance = state.instances.find((candidate) => (
      candidate.id === instanceId && candidate.ownerAccountId === accountId
    ));
    if (!account || !instance) {
      throw new HomeDomainError(404, "instance_not_found", "This Cockpit is not linked to your Account.");
    }
    return {
      cockpitPath: normalizeCockpitLocation(instance.cockpitPath),
      identity: {
        issuer: account.issuer,
        subject: account.subject,
        email: account.email,
        displayName: account.displayName,
      },
    };
  }

  revoke(token: string | null): void {
    if (!token?.startsWith("home1.")) return;
    const target = digest(token);
    this.repository.update((state) => {
      state.sessions = state.sessions.filter((session) => session.digest !== target);
    });
  }

  ensureConfiguredInstance(accountId: string, configured: ConfiguredInstance): void {
    let cockpitLocation: string;
    try {
      cockpitLocation = normalizeCockpitLocation(configured.cockpitPath);
    } catch {
      throw new Error("invalid configured Instance");
    }
    if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(configured.id)
        || !configured.name.trim() || configured.name.length > 80
        || cockpitLocation.length > 512) {
      throw new Error("invalid configured Instance");
    }
    const publicKeyPem = configured.publicKeyPem ?? null;
    const thumbprint = configured.publicKeyThumbprint ?? null;
    if ((publicKeyPem === null) !== (thumbprint === null)
        || (publicKeyPem !== null && publicKeyThumbprint(publicKeyPem) !== thumbprint)) {
      throw new Error("configured Instance public key does not match its thumbprint");
    }
    const now = timestamp(this.clock);
    this.repository.update((state) => {
      if (!state.accounts.some((account) => account.id === accountId)) throw new Error("official Account not found");
      const existing = state.instances.find((instance) => instance.id === configured.id);
      if (existing && existing.ownerAccountId !== accountId) throw new Error("configured Instance is already owned");
      if (existing) {
        state.instances = state.instances.map((instance) => instance.id === existing.id ? {
          ...instance,
          name: configured.name,
          placement: configured.placement,
          cockpitPath: cockpitLocation,
          version: configured.version,
          publicKeyPem: publicKeyPem ?? existing.publicKeyPem,
          publicKeyThumbprint: thumbprint ?? existing.publicKeyThumbprint,
          status: "ready",
          statusReason: "healthy",
          lastSeenAt: now,
          updatedAt: now,
        } : instance);
        return;
      }
      const hasPrimary = state.instances.some((instance) => (
        instance.ownerAccountId === accountId && instance.primary
      ));
      state.instances.push({
        id: configured.id,
        ownerAccountId: accountId,
        name: configured.name,
        placement: configured.placement,
        status: "ready",
        statusReason: "healthy",
        cockpitPath: cockpitLocation,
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

  updateComponents(
    accountId: string,
    instanceId: string,
    expectedRevision: number,
    enabledComponents: readonly HomeComponentId[],
  ): HomeInstanceView {
    if (!Number.isSafeInteger(expectedRevision) || expectedRevision < 1) {
      throw new HomeDomainError(400, "invalid_components_revision", "A valid Component revision is required.");
    }
    if (!Array.isArray(enabledComponents) || enabledComponents.length < 1
        || enabledComponents.length > COMPONENT_IDS.size
        || new Set(enabledComponents).size !== enabledComponents.length
        || enabledComponents.some((component) => !COMPONENT_IDS.has(component))) {
      throw new HomeDomainError(400, "invalid_components", "Choose each known Component at most once.");
    }
    if (!enabledComponents.includes("core")) {
      throw new HomeDomainError(400, "core_required", "Core is required and cannot be hidden.");
    }
    const selected = new Set(enabledComponents);
    const canonicalComponents = [...COMPONENT_IDS].filter((component) => selected.has(component));
    let updated: OfficialInstanceRecord | null = null;
    const now = timestamp(this.clock);
    this.repository.update((state) => {
      const instance = state.instances.find((candidate) => candidate.id === instanceId);
      if (!instance || instance.ownerAccountId !== accountId) {
        throw new HomeDomainError(404, "instance_not_found", "This Instance is not linked to your Account.");
      }
      if (instance.componentsRevision !== expectedRevision) {
        throw new HomeDomainError(409, "components_changed", "Component settings changed. Review the latest selection.");
      }
      updated = {
        ...instance,
        enabledComponents: canonicalComponents,
        componentsRevision: instance.componentsRevision + 1,
        updatedAt: now,
      };
      state.instances = state.instances.map((candidate) => candidate.id === instance.id ? updated! : candidate);
    });
    if (!updated) throw new Error("Component settings were not persisted");
    return instanceView(updated);
  }

  home(accountId: string, billingMode: HomeView["billing_mode"]): HomeView {
    const state = this.repository.read();
    const account = state.accounts.find((candidate) => candidate.id === accountId);
    if (!account) throw new Error("official Account not found");
    const instances = state.instances
      .filter((instance) => instance.ownerAccountId === accountId)
      .sort((left, right) => Number(right.primary) - Number(left.primary)
        || Date.parse(right.updatedAt) - Date.parse(left.updatedAt))
      .map((instance) => instanceView(instance, this.clock()));
    const primary = instances.find((instance) => instance.primary) ?? instances[0] ?? null;
    const nextAction: HomeView["next_action"] = instances.length === 0
      ? "choose_placement"
      : instances.length > 1
        ? "choose_instance"
        : primary?.status === "ready"
          ? "open_cockpit"
          : "resume_setup";
    return {
      schema: HOME_API_SCHEMA,
      account: accountView(account),
      instances,
      primary_instance_id: primary?.id ?? null,
      next_action: nextAction,
      catalog_version: CATALOG_VERSION,
      billing_mode: billingMode,
    };
  }
}

