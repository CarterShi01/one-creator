import type {
  AutomationPage,
  CockpitOverview,
  CreateOptions,
  NotebookPage,
  ResourcePage,
  SourceObservation,
  SpacePage,
  SystemPage,
} from "@oc/contract/experience";
import type { AuthorityReadSet } from "@oc/contract/authority-read";
import { buildCronJobs } from "./cron";
import {
  buildFocus,
  buildInfra,
  buildProjects,
  buildTeam,
  redactPage,
} from "./project";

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
  ) as Record<string, SourceObservation>;
}

export function overviewOf(value: AuthorityReadSet): CockpitOverview {
  return redactPage({
    assembled_at: value.observed_at,
    focus: buildFocus(value),
    sources: observations(value),
  });
}

export function spacePageOf(value: AuthorityReadSet): SpacePage {
  return redactPage({
    observed_at: value.observed_at,
    projects: buildProjects(value),
    team: buildTeam(value),
    infra: buildInfra(value),
    infra_findings: value.infra?.findings ?? [],
    sources: observations(value),
  });
}

export function resourcePageOf(value: AuthorityReadSet, _kind: string, _id: string): ResourcePage {
  return spacePageOf(value);
}

export function automationPageOf(value: AuthorityReadSet): AutomationPage {
  const jobs = buildCronJobs(value);
  return redactPage({
    observed_at: value.observed_at,
    jobs,
    scheduler: value.scheduler ?? null,
    source: observations(value).cron ?? {
      ok: jobs !== null,
      state: jobs === null ? "unavailable" : jobs.length ? "ok" : "empty",
      fetched_at: value.observed_at,
    },
  });
}

export function notebookPageOf(value: AuthorityReadSet): NotebookPage {
  const notebook = Array.isArray(value.learning?.notebook) ? value.learning.notebook : null;
  return redactPage({
    observed_at: value.observed_at,
    notebook,
    sources: Object.fromEntries(Object.entries(observations(value)).filter(([name]) =>
      name === "notebook")),
  });
}

export function systemPageOf(value: AuthorityReadSet): SystemPage {
  return redactPage({
    observed_at: value.observed_at,
    sources: observations(value),
    storage: value.storage ?? null,
  });
}

export function createOptionsOf(value: AuthorityReadSet): CreateOptions {
  return redactPage({
    observed_at: value.observed_at,
    projects: buildProjects(value),
    team: buildTeam(value),
    infra: buildInfra(value),
  });
}
