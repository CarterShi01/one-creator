import type {
  HomeComponentId,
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
  readonly enabledComponents: readonly HomeComponentId[];
  readonly primary: boolean;
  readonly createdAt: string;
  readonly updatedAt: string;
}

export interface OfficialHomeState {
  readonly schema: "contextoctopus.home-state/1";
  readonly revision: number;
  readonly accounts: readonly OfficialAccountRecord[];
  readonly sessions: readonly OfficialSessionRecord[];
  readonly instances: readonly OfficialInstanceRecord[];
  readonly checkouts: readonly never[];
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

