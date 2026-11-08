/** Provider observations, not OC credential activity or copied install receipts. */
export interface ManagedAgentLauncher {
  agent: string;
  label: string;
  command: string;
  resume_command: string;
  resident_command?: string;
  check_command?: string;
  prepare_command?: string;
  strategy?: "native" | "sdk";
  resume?: "provider" | "cold" | "none";
}

/** Anonymous software instructions; never an admission or workload credential. */
export interface AgentSetupContract {
  schema_version: "oc.agent-setup/1";
  product: "ContextOctopus";
  oc_origin: string;
  setup_url: string;
  contract_url: string;
  software: {
    state: "available" | "unavailable";
    source: "selected_oc";
    version: string | null;
    verification: "signed_or_pinned_release";
    reason: string | null;
  };
  provider: { state: "available" | "unavailable"; server_url: string | null };
  capability_tiers?: Array<{
    id: "connected" | "notified" | "managed";
    rank: 1 | 2 | 3;
    meaning: string;
  }>;
  entry_targets?: Array<{
    id: string;
    label: string;
    default_install_tier: "connected" | "notified" | "managed";
    available_tiers: Array<"connected" | "notified" | "managed">;
    connection: { state: "supported"; mode: "mcp-oauth"; template: string };
    notification: {
      state: "supported" | "conditional" | "unsupported";
      mode: "provider-message" | "webhook-trigger" | "next-activity-hook" | "none";
      adapter: string | null;
      delivery_semantics: string;
      requires: string[];
    };
    management: { state: "supported" | "unsupported"; reason?: string };
  }>;
  platforms: Array<{
    platform: "linux" | "macos" | "windows";
    entrance_url: string;
    readme_url: string;
    bootstrap_command: string | null;
    enrollment_command: string | null;
    requirements: string[];
  }>;
  agents: Array<{
    name: string;
    label: string;
    mcp: "supported";
    managed_entry: string | null;
    native_daily_sessions: "unsupported" | "unverified";
    capability_tier?: "connected" | "notified" | "managed";
  }>;
  consent: {
    mcp: { required: true; scope: string };
    host: { required: true; optional: true; scope: string };
  };
  authorization: {
    authority: "selected_oc";
    request_path: "/v1/account/device-authorizations";
    exchange_path: "/v1/account/device-authorizations/exchange";
    browser_path: "/link";
    continuation: "one_time_code_to_requesting_agent";
  };
  limitations: string[];
}

export interface RuntimeConnectionSetup {
  agent_setup_url?: string | null;
  agent_instruction?: string | null;
  bootstrap_command: string | null;
  windows_claude_command: string | null;
  connect_command: string | null;
  provider_url: string | null;
  can_open_workbench: boolean;
  sso_enabled: boolean;
  managed_agent_launchers: ManagedAgentLauncher[];
}

/** A Machine this account admitted, whether or not it runs a Host. */
export interface EnrolledMachine {
  machine_ref: string;
  label: string | null;
  last_seen: string | null;
  /** "unknown" means the Provider was unreadable, never "not enabled". */
  resident_state: "enabled" | "not-enabled" | "unknown";
  host_ref: string | null;
  online: boolean | null;
  /** The sentence a person hands to the Agent on that Machine. */
  enable_prompt: string | null;
  /** Carries --machine, so the Host it pairs is never quarantined. */
  enable_command: string | null;
}

export interface RuntimeOnboarding {
  schema_version: "oc.runtime-onboarding/1";
  inventory_scope: "oc_configured_provider";
  availability: string;
  observed_at: string | null;
  owner_ref: string;
  error?: { code: string; message: string };
  hosts: Array<{
    ref: string;
    name: string | null;
    online: boolean | null;
    status: string;
    observed_at: string;
    machine_ref: string | null;
    checks: Array<{
      harness: string;
      state: "ready" | "binary-missing" | "needs-auth" | "version-too-low" | "unknown";
      usable: boolean;
    }>;
  }>;
  /** Admitted Machines. ``null`` means not read — it never means "none". */
  machines: EnrolledMachine[] | null;
  setup: {
    agent_setup_url?: string | null;
    agent_instruction?: string | null;
    bootstrap_command: string | null;
    windows_claude_command: string | null;
    connect_command: string | null;
    provider_url: string | null;
    managed_agent_launchers: ManagedAgentLauncher[];
  };
}
