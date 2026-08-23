import type { ActivityCandidateSource, CockpitSnapshot } from "../types";
import type { DomainKey } from "../nav";
import { GoalDomain } from "./GoalDomain";
import { InfraDomain } from "./InfraDomain";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";
import { ResourceObjectPage } from "./ResourceObjectPage";
import { domainForResourceObject, type ResourceObjectRef } from "../resource-object";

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
}: {
  kind: DomainKey;
  snapshot: CockpitSnapshot;
  objectRef: ResourceObjectRef | null;
  onOpenObject: (ref: ResourceObjectRef) => void;
  onBackObject: () => void;
  onTeamNote?: (title: string) => void;
  onOpenWorkItem?: (id: string) => void;
  onCreateProject?: () => void;
  /** 记下「这个目录不会变成项目」。不传 = 只读视图(公网 panel 就是这样)。 */
  onDismissCandidate?: (candidate: ActivityCandidateSource) => void;
  sharedProjects?: boolean;
}) {
  if (objectRef && domainForResourceObject(objectRef) === kind) {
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
    return <GoalDomain areas={snapshot.areas ?? []} goals={snapshot.goals ?? []} onOpenObject={onOpenObject} />;
  }
  if (kind === "projects") {
    return (
      <ProjectDomain
        groups={snapshot.projects}
        shared={sharedProjects}
        onOpenObject={onOpenObject}
        onCreate={onCreateProject}
      />
    );
  }
  if (kind === "team") return <TeamDomain team={snapshot.team} onOpenObject={onOpenObject} />;
  return (
    <InfraDomain
      groups={snapshot.infra}
      findings={snapshot.infraFindings}
      activity={snapshot.activity}
      onDismiss={onDismissCandidate}
      onOpenObject={onOpenObject}
    />
  );
}
