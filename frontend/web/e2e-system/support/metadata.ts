import type { TestDetails } from "@playwright/test";

export type JourneyArea =
  | "account"
  | "direction"
  | "work"
  | "automation"
  | "assistant"
  | "information"
  | "mobile"
  | "team"
  | "workspace"
  | "system";

export type JourneyRisk = "critical" | "high" | "medium";

export interface JourneyMetadata {
  readonly id: `J${number}`;
  readonly area: JourneyArea;
  readonly risk: JourneyRisk;
  readonly cases: readonly `C${number}`[];
  readonly smoke?: boolean;
  readonly modes?: readonly ("contract" | "full")[];
  readonly evidence?: "contract" | "deployed" | "real-agent";
}

/**
 * Playwright includes details tags in --grep matching and in its HTML report.
 * Cases remain checkpoints inside one coherent Journey; selecting one affected
 * case intentionally re-runs its whole Journey so prerequisite state is real.
 */
export function journey(meta: JourneyMetadata): TestDetails {
  return {
    tag: [
      `@journey:${meta.id.toLowerCase()}`,
      `@area:${meta.area}`,
      `@risk:${meta.risk}`,
      ...meta.cases.map((id) => `@case:${id.toLowerCase()}`),
      ...(meta.smoke ? ["@smoke"] : []),
      ...(meta.modes ?? ["contract"]).map((mode) => `@mode:${mode}`),
      `@evidence:${meta.evidence ?? "contract"}`,
    ],
    annotation: [
      { type: "journey", description: meta.id },
      { type: "cases", description: meta.cases.join(",") },
    ],
  };
}
