import { DomainHeading, EmptyNotice } from "./DomainBits";
import { TeamPortalView } from "./team/TeamPortalView";
import type { ResourceObjectRef } from "../resource-object";
import type { TeamSummary } from "../types";

/**
 * The team domain, answering "what capability am I using."
 *
 * Renders the resource portal when the snapshot carries a portal field;
 * when it doesn't, this is stated plainly as unavailable, never faked
 * with a role count standing in for the object view.
 */
export function TeamDomain({
  team,
  onOpenObject,
}: {
  team: TeamSummary;
  onOpenObject: (ref: ResourceObjectRef) => void;
}) {
  const portal = team.portal;

  if (!portal) {
    return (
      <section className="grid gap-3">
        <DomainHeading title="团队" />
        <EmptyNotice text="Team Portal 对象投影不可用。已拒绝回退到角色计数;请修复 team/.gen/views/portal.json 或 Brain Team 源。" />
      </section>
    );
  }

  const kinds = portal.stats.by_kind.map((k) => `${k.kind} ${k.count}`).join(" · ");

  return (
    <section className="grid gap-3.5">
      <DomainHeading title="团队" />

      <div className="oc-statstrip">
        <Stat label="角色" value={portal.stats.roles} />
        <Stat label="资源" value={portal.stats.resources} note={kinds} />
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
