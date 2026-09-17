import { appendFileSync } from "node:fs";

export type OwnedResource = {
  readonly kind: "task" | "runtime-session";
  readonly ref: string;
  readonly project?: string;
  readonly task_id?: string;
  readonly experience_link?: string;
};

/**
 * A live Journey may register only the exact ref returned by the authority.
 * The runner later imports this append-only list into the run receipt; no
 * title-prefix discovery is used when the Founder requests cleanup.
 */
export function registerOwnedResource(resource: OwnedResource): void {
  const path = process.env.OC_E2E_RESOURCE_LOG;
  if (!path || process.env.OC_E2E_MODE !== "full") return;
  appendFileSync(path, `${JSON.stringify(resource)}\n`, { encoding: "utf8", mode: 0o600 });
}
