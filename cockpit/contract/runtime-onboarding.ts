/** Provider observations, not OC credential activity or copied install receipts. */
export interface ManagedAgentLauncher {
  agent: "pi" | "codex" | "claude";
  label: string;
  command: string;
  resume_command: string;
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
  setup: {
    bootstrap_command: string | null;
    windows_claude_command: string | null;
    connect_command: string | null;
    provider_url: string | null;
    managed_agent_launchers: ManagedAgentLauncher[];
  };
}
