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

export interface RuntimeConnectionSetup {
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
    bootstrap_command: string | null;
    windows_claude_command: string | null;
    connect_command: string | null;
    provider_url: string | null;
    managed_agent_launchers: ManagedAgentLauncher[];
  };
}
