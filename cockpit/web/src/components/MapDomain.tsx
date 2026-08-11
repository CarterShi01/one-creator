import type { CockpitSnapshot } from "../types";
import type { DomainKey } from "../nav";
import { GoalDomain } from "./GoalDomain";
import { InfraDomain } from "./InfraDomain";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";
import { ResourceObjectPage } from "./ResourceObjectPage";
import { domainForResourceObject, type ResourceObjectRef } from "../resource-object";

/** 四个上下文索引的统一入口。组件仍读同一份 read-model,不复制任何状态。 */
export function MapDomain({
  kind,
  snapshot,
  objectRef,
  onOpenObject,
  onBackObject,
  onTeamNote,
  onCreateProject,
  sharedProjects = false,
}: {
  kind: DomainKey;
  snapshot: CockpitSnapshot;
  objectRef: ResourceObjectRef | null;
  onOpenObject: (ref: ResourceObjectRef) => void;
  onBackObject: () => void;
  onTeamNote?: (title: string) => void;
  onCreateProject?: () => void;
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
  return <InfraDomain groups={snapshot.infra} findings={snapshot.infraFindings} onOpenObject={onOpenObject} />;
}
