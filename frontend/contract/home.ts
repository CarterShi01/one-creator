export const HOME_STATE_SCHEMA_V1 = "contextoctopus.home-state/1";
export const HOME_STATE_SCHEMA_V2 = "contextoctopus.home-state/2";
export const HOME_STATE_SCHEMA_V3 = "contextoctopus.home-state/3";
export const HOME_STATE_SCHEMA_V4 = "contextoctopus.home-state/4";
export const HOME_STATE_SCHEMA_V5 = "contextoctopus.home-state/5";
export const HOME_STATE_SCHEMA = "contextoctopus.home-state/6";
export const HOME_API_SCHEMA = "contextoctopus.home/1";
export const HOME_CATALOG_SCHEMA = "contextoctopus.catalog/1";
export const HOME_INSTALL_OPTIONS_SCHEMA = "contextoctopus.install-options/1";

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
export type HomeActivationStatus = "free" | "activating" | "ready" | "needs_attention";
export type HomeCheckoutStatus = "pending" | "completed" | "cancelled" | "failed";
export type HomeInstallOptionStatus = "available" | "unavailable";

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
  readonly billing: {
    readonly currency: "usd";
    readonly amount_minor: number;
    readonly interval: "month";
  } | null;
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
  readonly activation_status: HomeActivationStatus;
  readonly enabled_components: readonly HomeComponentId[];
  readonly components_revision: number;
  readonly primary: boolean;
}

export interface HomeCheckoutView {
  readonly id: string;
  readonly instance_id: string;
  readonly instance_name: string;
  readonly target_plan_id: HomePlanId;
  readonly catalog_version: number;
  readonly currency: "usd";
  readonly amount_minor: number;
  readonly interval: "month";
  readonly status: HomeCheckoutStatus;
  readonly status_reason: string;
  readonly preview: true;
  readonly created_at: string;
  readonly updated_at: string;
}

export interface HomeActivationView {
  readonly instance_id: string;
  readonly plan_id: HomePlanId;
  readonly status: HomeActivationStatus;
  readonly key_id: string | null;
  readonly issued_at: string | null;
  readonly expires_at: string | null;
  readonly offline_grace_until: string | null;
}

export interface HomeInstallOptionView {
  readonly placement: HomePlacement;
  readonly status: HomeInstallOptionStatus;
  readonly delivery: "verified_installer" | "provider_marketplace";
  readonly action_label: string;
  readonly action_url: string | null;
  readonly command: string | null;
  readonly release_version: string | null;
  readonly reason: string | null;
}

export interface HomeInstallOptionsView {
  readonly schema: typeof HOME_INSTALL_OPTIONS_SCHEMA;
  readonly options: readonly HomeInstallOptionView[];
}

export interface HomeMachineActivationView {
  readonly schema: "contextoctopus.instance-activation/1";
  readonly instance_id: string;
  readonly plan_id: HomePlanId;
  readonly catalog_version: number;
  readonly activation_token: string | null;
  readonly verification_keys: readonly {
    readonly key_id: string;
    readonly public_key_pem: string;
  }[];
  readonly refreshed_at: string;
}

export interface HomeClaimPreview {
  readonly claim_id: string;
  readonly instance_id: string;
  readonly instance_name: string;
  readonly placement: HomePlacement;
  readonly version: string | null;
  /** Where this OC is reached, as signed by the OC itself. Absent from older services. */
  readonly cockpit_location?: string;
  readonly key_fingerprint: string;
  readonly expires_at: string;
  readonly state: "pending" | "claimed";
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
