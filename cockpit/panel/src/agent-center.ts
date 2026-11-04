import type { AgentCenterPage } from "../../contract/agent-center.js";
import type { RuntimeCenterPage } from "../../contract/runtime-center.js";
import type { RuntimeOnboarding } from "../../contract/runtime-onboarding.js";

function latestObservation(runtime: RuntimeCenterPage, connections: RuntimeOnboarding): string {
  const values = [runtime.observed_at, connections.observed_at]
    .filter((value): value is string => typeof value === "string" && value.length > 0)
    .sort();
  return values.at(-1) ?? runtime.observed_at;
}

/** Compose authorities without flattening or copying either owner's fields. */
export function agentCenterPage(
  runtime: RuntimeCenterPage,
  connections: RuntimeOnboarding,
): AgentCenterPage {
  return {
    schema_version: "oc.agent-center/1",
    observed_at: latestObservation(runtime, connections),
    runtime,
    connections,
  };
}
