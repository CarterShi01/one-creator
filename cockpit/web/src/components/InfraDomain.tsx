import { DomainHeading } from "./DomainBits";
import { InfraView } from "./infra/InfraView";
import type { ResourceObjectRef } from "../resource-object";
import type { InfraGroup } from "../types";

/**
 * The infra domain, answering "what can I command."
 * The scaffolding lives here; the content lives in a dedicated view — one
 * table with two orthogonal dimensions, category and layer.
 *
 * Scheduled jobs have moved out of this channel entirely, promoted to
 * their own top-level channel. The criterion is a different question:
 * infra answers "do I have the cron capability at all" (capability
 * inventory), while that channel answers "how did today's jobs actually
 * run" (a daily production fact to scan). The former gets checked once a
 * quarter, the latter daily — mixed into one page, the high-frequency one
 * would get drowned out by the low-frequency one.
 */
export function InfraDomain({
  groups,
  findings,
  onOpenObject,
}: {
  groups: InfraGroup[];
  /** Declaration-layer structural findings, projected separately from runtime alerts. */
  findings?: string[];
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="基础设施" />
      <InfraView groups={groups} findings={findings} onOpenObject={onOpenObject} />
    </section>
  );
}
