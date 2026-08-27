import type {
  AutomationPage,
  CockpitOverview,
  CreateOptions,
  DeskPage,
  KnowledgePage,
  SpacePage,
  ResourcePage,
  SystemPage,
  WorkPage,
} from "../../contract/experience.js";
import type { ExperienceProjection } from "../../contract/cockpit.js";

/**
 * Page-contract projectors over one request's ephemeral authority read set.
 */
export function overviewOf(value: ExperienceProjection): CockpitOverview {
  return {
    assembled_at: value.observed_at,
    focus: value.focus,
    messages: value.messages,
    workitems: value.workitems,
    sources: value.sources,
  };
}

export function resourcePageOf(value: ExperienceProjection, kind: string, id: string): ResourcePage {
  const page = spacePageOf(value);
  const projectSlugs = kind === "project" ? [id]
    : kind === "area" ? page.projects.flatMap((group) => group.projects)
        .filter((project) => project.area === id).map((project) => project.slug)
    : kind === "goal" ? page.projects.flatMap((group) => group.projects)
        .filter((project) => project.goals?.includes(id)).map((project) => project.slug)
    : [];
  const projects = new Set(projectSlugs);
  return {
    ...page,
    messages: value.messages.filter((message) =>
      message.origin?.slug === id || projectSlugs.includes(message.origin?.slug ?? "")
      || message.evidence_ref.href.includes(`/${kind}/${id}/`)),
    workitems: value.workitems == null ? null : value.workitems.filter((item) =>
      projects.has(item.project.href.replace(/^project:\/\//, ""))
      || item.current_roles?.some((role) => kind === "role" && role.href === `agent://${id}`)),
  };
}

export function workPageOf(value: ExperienceProjection): WorkPage {
  return {
    observed_at: value.observed_at,
    workitems: value.workitems,
    runs: value.runs,
    runners: value.runners ?? null,
    records: value.records,
    boards: value.boards_detail,
    graphs: value.board_graphs,
    sources: value.sources,
  };
}

export function spacePageOf(value: ExperienceProjection): SpacePage {
  return {
    observed_at: value.observed_at,
    areas: value.areas,
    goals: value.goals,
    projects: value.projects,
    team: value.team,
    infra: value.infra,
    activity: value.activity,
    infra_findings: value.infraFindings,
    sources: value.sources,
  };
}

export function automationPageOf(value: ExperienceProjection): AutomationPage {
  return {
    observed_at: value.observed_at,
    jobs: value.cron,
    source: value.sources.cron ?? {
      ok: value.cron !== null,
      state: value.cron === null ? "unavailable" : value.cron.length ? "ok" : "empty",
      fetched_at: value.observed_at,
    },
  };
}

export function knowledgePageOf(value: ExperienceProjection): KnowledgePage {
  return {
    observed_at: value.observed_at,
    notebook: value.notebook,
    memory: value.memory,
    sources: Object.fromEntries(Object.entries(value.sources).filter(([name]) =>
      name === "notebook" || name === "memory")),
  };
}

export function deskPageOf(value: ExperienceProjection): DeskPage {
  return {
    observed_at: value.observed_at,
    desk: value.desk,
    source: value.sources.desk ?? {
      ok: value.desk !== null,
      state: value.desk === null ? "unavailable" : "ok",
      fetched_at: value.observed_at,
    },
  };
}

export function systemPageOf(value: ExperienceProjection): SystemPage {
  return {
    observed_at: value.observed_at,
    sources: value.sources,
    storage: value.storage,
    runners: value.runners ?? null,
  };
}

export function createOptionsOf(value: ExperienceProjection): CreateOptions {
  return {
    observed_at: value.observed_at,
    projects: value.projects,
    areas: value.areas,
    goals: value.goals,
    team: value.team,
    infra: value.infra,
  };
}
