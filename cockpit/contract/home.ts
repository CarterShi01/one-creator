export const HOME_STATE_SCHEMA = "contextoctopus.home-state/1";
export const HOME_API_SCHEMA = "contextoctopus.home/1";
export const HOME_CATALOG_SCHEMA = "contextoctopus.catalog/1";

export type HomePlanId = "free" | "personal_pro" | "enterprise";
export type HomeComponentId = "core" | "projects" | "work" | "expert_teams";
export type HomePlacement = "local" | "recommended_cloud" | "existing_server";
export type HomeInstanceStatus = (
  | "preparing"
  | "waiting_for_claim"
  | "ready"
  | "offline"
  | "needs_attention"
);

export interface HomeAccountView {
  readonly id: string;
  readonly email: string;
  readonly display_name: string;
}

export interface HomePlanView {
  readonly id: HomePlanId;
  readonly name: string;
  readonly audience: string;
  readonly capabilities: readonly string[];
  readonly self_serve: boolean;
}

export interface HomeComponentView {
  readonly id: HomeComponentId;
  readonly name: string;
  readonly promise: string;
  readonly required: boolean;
  readonly default_enabled: boolean;
}

export interface HomeCatalogView {
  readonly schema: typeof HOME_CATALOG_SCHEMA;
  readonly version: number;
  readonly plans: readonly HomePlanView[];
  readonly components: readonly HomeComponentView[];
}

export interface HomeInstanceView {
  readonly id: string;
  readonly name: string;
  readonly placement: HomePlacement;
  readonly status: HomeInstanceStatus;
  readonly status_reason: string;
  readonly cockpit_path: string;
  readonly version: string | null;
  readonly last_seen_at: string | null;
  readonly plan_id: HomePlanId;
  readonly enabled_components: readonly HomeComponentId[];
  readonly primary: boolean;
}

export interface HomeView {
  readonly schema: typeof HOME_API_SCHEMA;
  readonly account: HomeAccountView;
  readonly instances: readonly HomeInstanceView[];
  readonly primary_instance_id: string | null;
  readonly next_action: "choose_placement" | "resume_setup" | "open_cockpit" | "choose_instance";
  readonly catalog_version: number;
  readonly billing_mode: "disabled" | "preview";
}

