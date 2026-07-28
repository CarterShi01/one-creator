import type { CockpitSnapshot } from "../types";
import type { DomainKey } from "../nav";
import { GoalDomain } from "./GoalDomain";
import { InfraDomain } from "./InfraDomain";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";

/** 四个上下文索引的统一入口。组件仍读同一份 read-model,不复制任何状态。 */
export function MapDomain({
  kind,
  snapshot,
  onTeamNote,
  sharedProjects = false,
}: {
  kind: DomainKey;
  snapshot: CockpitSnapshot;
  onTeamNote?: (title: string) => void;
  sharedProjects?: boolean;
}) {
  if (kind === "goals") {
    return <GoalDomain areas={snapshot.areas ?? []} goals={snapshot.goals ?? []} />;
  }
  if (kind === "projects") return <ProjectDomain groups={snapshot.projects} shared={sharedProjects} />;
  if (kind === "team") return <TeamDomain team={snapshot.team} onNote={onTeamNote} />;
  return <InfraDomain groups={snapshot.infra} />;
}
