import { ActivityCandidates } from "./infra/ActivityCandidates";
import { ActivityPanorama } from "./infra/ActivityPanorama";
import { DomainHeading } from "./DomainBits";
import { InfraView } from "./infra/InfraView";
import type { ResourceObjectRef } from "../resource-object";
import type { ActivityCandidateSource, ActivityPanoramaSource, InfraGroup } from "../types";
import { SourceStateNotice } from "./States";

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
 *
 * The observed half sits directly below the declared one, on the same page and
 * deliberately not on its own channel: "which seats should exist" and "are they
 * actually running" are two halves of one question, and answering them in two
 * places is how a person ends up comparing two screens by hand. A left-column
 * entry would also have to carry a badge, and a badge means "this many things
 * need you" — an observation never does.
 */
export function InfraDomain({
  groups,
  findings,
  activity,
  onDismiss,
  onOpenObject,
  source,
}: {
  groups: InfraGroup[];
  /** Declaration-layer structural findings, projected separately from runtime alerts. */
  findings?: string[];
  /** Observed seat presence. `null` means the source failed — never "nothing is running". */
  activity?: ActivityPanoramaSource | null;
  /** Records that a directory will not become a project. Absent = read-only view. */
  onDismiss?: (candidate: ActivityCandidateSource) => void;
  onOpenObject: (ref: ResourceObjectRef) => void;
  source?: { ok: boolean; state?: string; detail?: string };
}) {
  if (groups.length === 0) {
    return (
      <section className="grid gap-3.5">
        <DomainHeading title="基础设施" level={2} />
        <SourceStateNotice source={source} noun="基础设施" emptyHint="声明中还没有基础设施对象。" />
        <ActivityPanorama activity={activity ?? null} />
      </section>
    );
  }
  return (
    <section className="grid gap-3.5">
      <DomainHeading title="基础设施" level={2} />
      <InfraView groups={groups} findings={findings} onOpenObject={onOpenObject} />
      <ActivityPanorama activity={activity ?? null} />
      <ActivityCandidates candidates={activity?.candidates ?? null} onDismiss={onDismiss} />
    </section>
  );
}
