import { DomainHeading } from "./DomainBits";
import { SourceStateNotice } from "./States";
import { TeamPortalView } from "./team/TeamPortalView";
import type { ResourceObjectRef } from "../resource-object";
import type { TeamSummary } from "../types";

/**
 * The team domain, answering "what capability am I using."
 *
 * Renders the resource portal when the page carries a portal field;
 * when it doesn't, this is stated plainly as unavailable, never faked
 * with a role count standing in for the object view.
 */
export function TeamDomain({
  team,
  onOpenObject,
  source,
  resourceSource,
}: {
  team: TeamSummary;
  onOpenObject: (ref: ResourceObjectRef) => void;
  source?: { ok: boolean; state?: string; detail?: string };
  resourceSource?: { ok: boolean; state?: string; detail?: string };
}) {
  const portal = team.portal;

  if (!portal) {
    return (
      <section className="grid gap-3">
        <DomainHeading title="团队" eyebrow="Capability" description="Role、Skill、Tool 与运行资源组成的能力系统。" level={2} />
        <SourceStateNotice source={source} noun="团队能力" />
      </section>
    );
  }

  const kinds = portal.stats.by_kind.map((k) => `${k.kind} ${k.count}`).join(" · ");

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="团队" eyebrow="Capability" description="Role、Skill、Tool 与运行资源组成的能力系统。" level={2} />

      {source && !source.ok && <SourceStateNotice source={source} noun="团队角色" />}
      {resourceSource && !resourceSource.ok && <SourceStateNotice source={resourceSource} noun="团队资源" />}

      <div className="oc-statstrip">
        <Stat label="Profile" value={portal.stats.roles} note="编译为 Role" />
        <Stat label="能力资源" value={portal.stats.resources} note={kinds} />
        <Stat label="来源" value={portal.stats.marketplaces} note="marketplace" />
        <Stat label="待晋级" value={portal.stats.pending_drafts ?? portal.drafts?.length ?? 0} note="drafts" tone={(portal.stats.pending_drafts ?? portal.drafts?.length ?? 0) > 0} />
        <Stat label="待收拾" value={portal.health.length} note="孤儿 / 描述过薄" tone={portal.health.length > 0} />
      </div>

      <TeamPortalView portal={portal} onOpenObject={onOpenObject} />
    </section>
  );
}

function Stat({ label, value, note, tone }: { label: string; value: number; note?: string; tone?: boolean }) {
  return (
    <div className="oc-stat">
      <span className="oc-eyebrow">{label}</span>
      <strong className="mono text-[22px] leading-none" style={{ color: tone ? "var(--warn)" : "var(--ink)" }}>
        {value}
      </strong>
      {note && (
        <span className="truncate text-[11px]" style={{ color: "var(--muted)" }} title={note}>
          {note}
        </span>
      )}
    </div>
  );
}
