import type {
  HomeActivationStatus,
  HomeComponentId,
  HomeCheckoutStatus,
  HomeInstanceStatus,
  HomePlacement,
  HomePlanId,
} from "../../../contract/home.js";

export interface OfficialAccountRecord {
  readonly id: string;
  readonly issuer: string;
  readonly subject: string;
  readonly email: string;
  readonly displayName: string;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface OfficialSessionRecord {
  readonly digest: string;
  readonly accountId: string;
  readonly createdAt: string;
  readonly expiresAt: string;
}

export interface OfficialInstanceRecord {
  readonly id: string;
  readonly ownerAccountId: string;
  readonly name: string;
  readonly placement: HomePlacement;
  readonly status: HomeInstanceStatus;
  readonly statusReason: string;
  readonly cockpitPath: string;
  readonly version: string | null;
  readonly lastSeenAt: string | null;
  readonly planId: HomePlanId;
  readonly activationStatus: HomeActivationStatus;
  readonly publicKeyPem: string | null;
  readonly publicKeyThumbprint: string | null;
  readonly enabledComponents: readonly HomeComponentId[];
  readonly componentsRevision: number;
  readonly activationRequestDigests: readonly string[];
  readonly primary: boolean;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface OfficialCheckoutRecord {
  readonly id: string;
  readonly accountId: string;
  readonly instanceId: string;
  readonly targetPlanId: HomePlanId;
  readonly catalogVersion: number;
  readonly currency: "usd";
  readonly amountMinor: number;
  readonly interval: "month";
  readonly status: HomeCheckoutStatus;
  readonly statusReason: string;
  readonly simulation: "success" | "failure" | "delayed";
  readonly idempotencyDigest: string;
  readonly returnTo: string;
  readonly eventId: string | null;
  readonly activationLeaseId: string | null;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface OfficialBillingEventRecord {
  readonly id: string;
  readonly provider: "preview";
  readonly providerEventId: string;
  readonly type: "checkout.completed";
  readonly checkoutId: string;
  readonly accountId: string;
  readonly instanceId: string;
  readonly targetPlanId: HomePlanId;
  readonly catalogVersion: number;
  readonly occurredAt: string;
  readonly consumedAt: string;
}

export interface OfficialActivationRecord {
  readonly leaseId: string;
  readonly accountId: string;
  readonly instanceId: string;
  readonly planId: HomePlanId;
  readonly catalogVersion: number;
  readonly keyId: string;
  readonly publicKeyThumbprint: string;
  readonly token: string;
  readonly issuedAt: string;
  readonly notBefore: string;
  readonly expiresAt: string;
  readonly offlineGraceUntil: string;
}

export interface OfficialClaimChallengeRecord {
  readonly id: string;
  readonly instanceId: string;
  readonly publicKeyPem: string;
  readonly publicKeyThumbprint: string;
  readonly nonceDigest: string;
  readonly createdAt: string;
  readonly expiresAt: string;
  readonly consumedAt: string | null;
}

export interface OfficialClaimRecord {
  readonly id: string;
  readonly challengeId: string;
  readonly instanceId: string;
  readonly instanceName: string;
  readonly placement: HomePlacement;
  readonly version: string | null;
  readonly cockpitPath: string;
  readonly publicKeyPem: string;
  readonly publicKeyThumbprint: string;
  readonly humanCodeDigest: string;
  readonly secretDigest: string;
  readonly state: "pending" | "accepted" | "expired";
  readonly ownerAccountId: string | null;
  readonly attempts: number;
  readonly exchangeNonceDigests: readonly string[];
  readonly createdAt: string;
  readonly expiresAt: string;
  readonly acceptedAt: string | null;
  readonly exchangedAt: string | null;
}

export interface OfficialNativeGrantRecord {
  readonly id: string;
  readonly state: string;
  readonly redirectUri: string;
  readonly challenge: string;
  readonly cancelDigest: string;
  readonly codeDigest: string | null;
  readonly accountId: string | null;
  readonly status: "pending" | "approved" | "consumed" | "cancelled";
  readonly createdAt: string;
  readonly expiresAt: string;
  readonly codeExpiresAt: string | null;
  readonly sessionDigest: string | null;
}

export interface OfficialHomeState {
  readonly schema: "contextoctopus.home-state/6";
  readonly revision: number;
  readonly accounts: readonly OfficialAccountRecord[];
  readonly sessions: readonly OfficialSessionRecord[];
  readonly instances: readonly OfficialInstanceRecord[];
  readonly checkouts: readonly OfficialCheckoutRecord[];
  readonly billingEvents: readonly OfficialBillingEventRecord[];
  readonly activations: readonly OfficialActivationRecord[];
  readonly claimChallenges: readonly OfficialClaimChallengeRecord[];
  readonly claims: readonly OfficialClaimRecord[];
  readonly nativeGrants: readonly OfficialNativeGrantRecord[];
  readonly checksum: string;
}

export type MutableOfficialHomeState = {
  -readonly [Key in keyof Omit<OfficialHomeState, "checksum">]:
    OfficialHomeState[Key] extends readonly (infer Item)[] ? Item[] : OfficialHomeState[Key];
};

export interface HomeRepository {
  read(): OfficialHomeState;
  update<Result>(mutation: (state: MutableOfficialHomeState) => Result): Result;
}
