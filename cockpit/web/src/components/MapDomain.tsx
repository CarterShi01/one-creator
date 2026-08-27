import type { ActivityCandidateSource } from "../types";
import type { ResourcePage, SpacePage } from "../../../contract/experience";
import type { DomainKey } from "../nav";
import { GoalDomain } from "./GoalDomain";
import { InfraDomain } from "./InfraDomain";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";
import { ResourceObjectPage } from "./ResourceObjectPage";
import { domainForResourceObject, type ResourceObjectRef } from "../resource-object";
import { DOMAINS } from "../nav";

/** The unified entry point for the four context indices. Components
 still read the same read model, never duplicating any state. */
export function MapDomain({
  kind,
  snapshot,
  objectRef,
  onOpenObject,
  onBackObject,
  onTeamNote,
  onOpenWorkItem,
  onCreateProject,
  onDismissCandidate,
  sharedProjects = false,
  onSelectKind,
}: {
  kind: DomainKey;
  snapshot: SpacePage | ResourcePage;
  objectRef: ResourceObjectRef | null;
  onOpenObject: (ref: ResourceObjectRef) => void;
  onBackObject: () => void;
  onTeamNote?: (title: string) => void;
  onOpenWorkItem?: (id: string) => void;
  onCreateProject?: () => void;
  /** 记下「这个目录不会变成项目」。不传 = 只读视图(公网 panel 就是这样)。 */
  onDismissCandidate?: (candidate: ActivityCandidateSource) => void;
  sharedProjects?: boolean;
  onSelectKind?: (kind: DomainKey) => void;
}) {
  const tabs = !objectRef && onSelectKind && (
    <div className="oc-page-head mb-3">
      <div>
        <h1 className="oc-page-title">空间</h1>
        <p className="m-0 mt-1 text-xs" style={{ color: "var(--muted)" }}>方向、项目与能力资源在同一个长期上下文中。</p>
      </div>
      <div className="oc-segment" role="tablist" aria-label="空间视图">
        {DOMAINS.map((domain) => (
          <button key={domain.key} type="button" role="tab" aria-selected={kind === domain.key}
            aria-pressed={kind === domain.key} onClick={() => onSelectKind(domain.key)}>{domain.label}</button>
        ))}
      </div>
    </div>
  );
  if (objectRef && domainForResourceObject(objectRef) === kind) {
    if (!("messages" in snapshot)) return <p className="oc-muted">正在读取对象资源…</p>;
    return (
      <ResourceObjectPage
        snapshot={snapshot}
        objectRef={objectRef}
        onOpen={onOpenObject}
        onBack={onBackObject}
        onTeamNote={onTeamNote}
        onOpenWorkItem={onOpenWorkItem}
      />
    );
  }
  if (kind === "goals") {
    return <>{tabs}<GoalDomain areas={snapshot.areas ?? []} goals={snapshot.goals ?? []}
      areaSource={snapshot.sources.areas} goalSource={snapshot.sources.goals} onOpenObject={onOpenObject} /></>;
  }
  if (kind === "projects") {
    return (
      <>{tabs}<ProjectDomain
        groups={snapshot.projects}
        shared={sharedProjects}
        onOpenObject={onOpenObject}
        onCreate={onCreateProject}
        source={snapshot.sources.projects}
      /></>
    );
  }
  if (kind === "team") return <>{tabs}<TeamDomain team={snapshot.team}
    source={snapshot.sources.team} resourceSource={snapshot.sources.team_resources} onOpenObject={onOpenObject} /></>;
  return (
    <>{tabs}<InfraDomain
      groups={snapshot.infra}
      findings={snapshot.infra_findings}
      activity={snapshot.activity}
      source={snapshot.sources.infra}
      onDismiss={onDismissCandidate}
      onOpenObject={onOpenObject}
    /></>
  );
}
