import type { ResourcePage, SpacePage } from "../../../contract/experience";
import type { DomainKey } from "../nav";
import { GoalDomain } from "./GoalDomain";
import { InfraDomain } from "./InfraDomain";
import { ProjectDomain } from "./ProjectDomain";
import { TeamDomain } from "./TeamDomain";
import { ResourceObjectPage } from "./ResourceObjectPage";
import { domainForResourceObject, type ResourceObjectRef } from "../resource-object";
import { DOMAINS } from "../nav";
import { PageScaffold, PageTabs } from "../ui";

/** The unified entry point for the four context indices. Components
 still read the same read model, never duplicating any state. */
export function MapDomain({
  kind,
  page,
  objectRef,
  onOpenObject,
  onBackObject,
  onTeamNote,
  onCreateProject,
  sharedProjects = false,
  onSelectKind,
}: {
  kind: DomainKey;
  page: SpacePage | ResourcePage;
  objectRef: ResourceObjectRef | null;
  onOpenObject: (ref: ResourceObjectRef) => void;
  onBackObject: () => void;
  onTeamNote?: (title: string) => void;
  onCreateProject?: () => void;
  sharedProjects?: boolean;
  onSelectKind?: (kind: DomainKey) => void;
}) {
  if (objectRef && domainForResourceObject(objectRef) === kind) {
    if (!("messages" in page)) return <p className="oc-muted">正在读取对象资源…</p>;
    return (
      <ResourceObjectPage
        page={page}
        objectRef={objectRef}
        onBack={onBackObject}
        onTeamNote={onTeamNote}
      />
    );
  }
  const content = kind === "goals" ? (
    <GoalDomain areas={page.areas ?? []} goals={page.goals ?? []}
      areaSource={page.sources.areas} goalSource={page.sources.goals} onOpenObject={onOpenObject} />
  ) : kind === "projects" ? (
    <ProjectDomain
      groups={page.projects}
      shared={sharedProjects}
      onOpenObject={onOpenObject}
      onCreate={onCreateProject}
      source={page.sources.projects}
    />
  ) : kind === "team" ? (
    <TeamDomain team={page.team} source={page.sources.team}
      resourceSource={page.sources.team_resources} onOpenObject={onOpenObject} />
  ) : (
    <InfraDomain groups={page.infra} findings={page.infra_findings}
      source={page.sources.infra} onOpenObject={onOpenObject} />
  );

  if (!onSelectKind) return content;
  return (
    <PageScaffold
      eyebrow="Cockpit / 空间"
      title="空间"
      description="方向、项目与能力资源在同一个长期上下文中。"
    >
      <PageTabs
        items={DOMAINS.map((domain) => ({ key: domain.key, label: domain.label }))}
        selectedKey={kind}
        onSelectionChange={(key) => onSelectKind(key as DomainKey)}
        ariaLabel="空间视图"
      >
        {content}
      </PageTabs>
    </PageScaffold>
  );
}
