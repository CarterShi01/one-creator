import type { RuntimeCenterPage } from "./runtime-center.js";
import type { RuntimeOnboarding } from "./runtime-onboarding.js";

/** One self-contained read model for the Agent primary product domain. */
export interface AgentCenterPage {
  schema_version: "oc.agent-center/1";
  observed_at: string;
  runtime: RuntimeCenterPage;
  connections: RuntimeOnboarding;
}
