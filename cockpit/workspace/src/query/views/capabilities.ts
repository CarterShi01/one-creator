/**
 * The L0 capability registry used by the ActionFlow exit-contract gate.
 *
 * It is deliberately small: this is neither an executable tool manifest nor a
 * system-description catalog. An entry only proves that an ActionFlow names an
 * existing atomic capability and that every commit lands on a write effect.
 */

export type CapabilityEffect = "read" | "navigate" | "write" | "execute";

export interface CapabilityDescriptor {
  id: string;
  effect: CapabilityEffect;
}

export const L0_CAPABILITIES = [
  { id: "ui.navigate", effect: "navigate" },
  { id: "ui.select-object", effect: "navigate" },
  { id: "ui.apply-filter", effect: "read" },
  { id: "ui.reveal-evidence", effect: "read" },
  { id: "resource.read", effect: "read" },
  { id: "profile.ask", effect: "read" },
  { id: "declaration.upsert", effect: "write" },
  { id: "task.create", effect: "write" },
  { id: "infra.manage", effect: "write" },
  { id: "recall.notebook", effect: "read" },
  { id: "notebook.capture", effect: "write" },
] as const satisfies readonly CapabilityDescriptor[];

export const CAPABILITY_IDS: ReadonlySet<string> = new Set(
  L0_CAPABILITIES.map((capability) => capability.id),
);

export const WRITE_CAPABILITY_IDS: ReadonlySet<string> = new Set(
  L0_CAPABILITIES
    .filter((capability) => capability.effect === "write")
    .map((capability) => capability.id),
);
