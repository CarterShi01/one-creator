/** Linux private-center update control: `GET|POST /v1/system/update`. */
export type InstanceUpdatePhase =
  | "idle" | "requested" | "checking" | "downloading" | "preparing" | "restarting"
  | "rolling_back" | "rolled_back" | "ready" | "failed";

export interface InstanceUpdate {
  readonly schema: "oc.instance-update/1";
  readonly managed: boolean;
  readonly automatic: boolean;
  readonly current_release: string | null;
  readonly current_version: string | null;
  readonly phase: InstanceUpdatePhase;
  readonly percent?: number | null;
  readonly candidate_release?: string | null;
  readonly rollback_release?: string | null;
  readonly updated_at?: string | null;
  readonly error?: string | null;
  readonly updated?: boolean | null;
  readonly can_update: boolean;
  readonly requested?: boolean;
}
