import type {
  AutomationPage,
  CockpitOverview,
  CreateOptions,
  DeskPage,
  KnowledgePage,
  ResourcePage,
  SourceObservation,
  SpacePage,
  SystemPage,
  WorkPage,
} from "../../contract/experience.js";
import type { AuthorityReadSet } from "../../contract/authority-read.js";
import { buildBoardGraphs, buildBoards, buildCronJobs } from "./board.js";
import {
  buildAreas,
  buildFocus,
  buildGoals,
  buildInfra,
  buildMessages,
  buildProjects,
  buildRecords,
  buildRuns,
  buildTeam,
  redactPage,
} from "./project.js";
import { buildWorkItems } from "./work-items.js";

/**
 * Build a bounded page DTO directly from this request's authority reads.
 * There is deliberately no all-pages intermediate projection.
 */
function observations(value: AuthorityReadSet): Record<string, SourceObservation> {
  return Object.fromEntries(
    Object.entries(value.sources ?? {}).map(([name, source]) => [
      name,
      source.error
        ? { ok: source.ok, state: source.state, detail: source.error, fetched_at: source.fetched_at }
        : { ok: source.ok, state: source.state, fetched_at: source.fetched_at },
    ]),
  );
}

function spaceParts(value: AuthorityReadSet) {
  const messages = buildMessages(value);
  const goals = buildGoals(value, messages);
  const areas = buildAreas(value, messages, goals);
  return { messages, goals, areas };
}

export function overviewOf(value: AuthorityReadSet): CockpitOverview {
  const { messages, goals, areas } = spaceParts(value);
  return redactPage({
    assembled_at: value.observed_at,
    focus: buildFocus(value, areas, goals),
    messages,
    workitems: buildWorkItems(value),
    sources: observations(value),
  });
}

export function spacePageOf(value: AuthorityReadSet): SpacePage {
  const { messages, goals, areas } = spaceParts(value);
  return redactPage({
    observed_at: value.observed_at,
    areas,
    goals,
    projects: buildProjects(value, messages),
    team: buildTeam(value),
    infra: buildInfra(value),
    // Unreachable stays null rather than looking like a confirmed empty panorama.
    activity: value.activity ?? null,
    infra_findings: value.infra?.findings ?? [],
    sources: observations(value),
  });
}

export function resourcePageOf(value: AuthorityReadSet, kind: string, id: string): ResourcePage {
  const page = spacePageOf(value);
  const projectSlugs = kind === "project" ? [id]
    : kind === "area" ? page.projects.flatMap((group) => group.projects)
        .filter((project) => project.area === id).map((project) => project.slug)
    : kind === "goal" ? page.projects.flatMap((group) => group.projects)
        .filter((project) => project.goals?.includes(id)).map((project) => project.slug)
    : [];
  const projects = new Set(projectSlugs);
  const messages = buildMessages(value);
  const workitems = buildWorkItems(value);
  return redactPage({
    ...page,
    messages: messages.filter((message) =>
      message.origin?.slug === id || projectSlugs.includes(message.origin?.slug ?? "")
      || message.evidence_ref.href.includes(`/${kind}/${id}/`)),
    workitems: workitems == null ? null : workitems.filter((item) =>
      projects.has(item.project.href.replace(/^project:\/\//, ""))
      || item.current_roles?.some((role) => kind === "role" && role.href === `agent://${id}`)),
  });
}

export function workPageOf(value: AuthorityReadSet): WorkPage {
  return redactPage({
    observed_at: value.observed_at,
    workitems: buildWorkItems(value),
    runs: buildRuns(value),
    runners: Array.isArray(value.runners) ? value.runners : null,
    records: buildRecords(value),
    boards: buildBoards(value),
    graphs: buildBoardGraphs(value),
    sources: observations(value),
  });
}

export function automationPageOf(value: AuthorityReadSet): AutomationPage {
  const jobs = buildCronJobs(value);
  return redactPage({
    observed_at: value.observed_at,
    jobs,
    source: observations(value).cron ?? {
      ok: jobs !== null,
      state: jobs === null ? "unavailable" : jobs.length ? "ok" : "empty",
      fetched_at: value.observed_at,
    },
  });
}

export function knowledgePageOf(value: AuthorityReadSet): KnowledgePage {
  const notebook = Array.isArray(value.learning?.notebook) ? value.learning.notebook : null;
  const memory = value.memory ?? (Array.isArray(value.learning?.memory)
    ? { global: [], projects: value.learning.memory, current: null }
    : null);
  return redactPage({
    observed_at: value.observed_at,
    notebook,
    memory,
    sources: Object.fromEntries(Object.entries(observations(value)).filter(([name]) =>
      name === "notebook" || name === "memory")),
  });
}

export function deskPageOf(value: AuthorityReadSet): DeskPage {
  const desk = value.desk ?? null;
  return redactPage({
    observed_at: value.observed_at,
    desk,
    source: observations(value).desk ?? {
      ok: desk !== null,
      state: desk === null ? "unavailable" : "ok",
      fetched_at: value.observed_at,
    },
  });
}

export function systemPageOf(value: AuthorityReadSet): SystemPage {
  return redactPage({
    observed_at: value.observed_at,
    sources: observations(value),
    storage: value.storage ?? null,
    runners: Array.isArray(value.runners) ? value.runners : null,
  });
}

export function createOptionsOf(value: AuthorityReadSet): CreateOptions {
  const { messages, goals, areas } = spaceParts(value);
  return redactPage({
    observed_at: value.observed_at,
    projects: buildProjects(value, messages),
    areas,
    goals,
    team: buildTeam(value),
    infra: buildInfra(value),
  });
}
