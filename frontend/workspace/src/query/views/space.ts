/**
 * Space / Today / Notebook / System pages composed from several `/v1` reads.
 * Ported from the Panel routes `/api/space*`, `/api/overview`,
 * `/api/automation`, `/api/notebook`, `/api/system/status`, `/api/create/options`.
 */
import type { AutomationPage, CockpitOverview, CreateOptions, NotebookPage, ResourcePage,
  SpaceIndexPage, SpacePage, SystemPage } from "@oc/contract/experience";
import type { AuthorityReadSet } from "@oc/contract/authority-read";
import { assembleAuthorityReadSet, spaceObjectResources, type ExperienceResource, type SpaceResourceKind } from "./assemble";
import { automationPageOf, createOptionsOf, notebookPageOf, overviewOf, resourcePageOf, spacePageOf, systemPageOf } from "./experience";
import { rejected, statusOf, type OcReader } from "./reader";

export interface ViewPrincipal {
  readonly id: string;
  readonly kind: string;
  readonly permissions: readonly string[];
}

export function hasPermission(principal: ViewPrincipal, permission: string): boolean {
  return principal.permissions.includes(permission);
}

/** Request-time composition for one resource. No cross-request data cache. */
export function readAuthorityResources(
  reader: OcReader,
  principal: ViewPrincipal,
  resources: readonly ExperienceResource[],
): Promise<AuthorityReadSet> {
  return assembleAuthorityReadSet(reader, new Set(principal.permissions), new Set(resources));
}

export async function overviewPage(reader: OcReader, principal: ViewPrincipal): Promise<CockpitOverview> {
  return overviewOf(await readAuthorityResources(reader, principal, ["focus"]));
}

export async function spacePage(reader: OcReader, principal: ViewPrincipal): Promise<SpacePage> {
  return spacePageOf(await readAuthorityResources(reader, principal,
    ["projects", "team", "team_resources", "team_drafts", "team_ops", "infra"]));
}

export async function automationPage(reader: OcReader, principal: ViewPrincipal): Promise<AutomationPage> {
  return automationPageOf(await readAuthorityResources(reader, principal, ["cron"]));
}

export async function notebookPage(reader: OcReader, principal: ViewPrincipal): Promise<NotebookPage> {
  return notebookPageOf(await readAuthorityResources(reader, principal, ["notebook"]));
}

export async function systemStatusPage(reader: OcReader, principal: ViewPrincipal): Promise<SystemPage> {
  return systemPageOf(await readAuthorityResources(reader, principal, ["storage", "infra"]));
}

export async function createOptions(reader: OcReader, principal: ViewPrincipal): Promise<CreateOptions> {
  return createOptionsOf(await readAuthorityResources(reader, principal, ["projects", "team", "team_resources", "infra"]));
}

export interface SpaceIndexQuery {
  readonly kind: string;
  readonly tag?: string;
  readonly q?: string;
  readonly cursor?: string;
  readonly limit?: number;
}

/** `/api/space-index`: a filtered, slug-ordered, cursor-paged Project index. */
export async function spaceIndexPage(reader: OcReader, principal: ViewPrincipal, input: SpaceIndexQuery): Promise<SpaceIndexPage> {
  const tag = input.tag ?? "";
  const query = (input.q ?? "").trim().toLocaleLowerCase();
  const cursor = input.cursor ?? "";
  const limit = input.limit ?? 30;
  if (input.kind !== "projects"
      || tag.length > 64 || query.length > 200
      || cursor.length > 128 || !Number.isInteger(limit) || limit < 1 || limit > 100) {
    throw rejected(400, "invalid_space_index_query");
  }
  const value = await readAuthorityResources(reader, principal, ["projects"]);
  const page = spacePageOf(value);
  const sourceRows = page.projects.flatMap((group) => group.projects);
  const rows = sourceRows.filter((row) => {
    const values = row as unknown as Record<string, unknown>;
    return (!tag || row.tags.includes(tag))
      && (!query || `${values.title ?? ""} ${values.slug ?? ""} ${values.description ?? ""} ${row.tags.join(" ")}`.toLocaleLowerCase().includes(query));
  }).sort((left, right) => left.slug.localeCompare(right.slug));
  const remaining = cursor ? rows.filter((row) => row.slug > cursor) : rows;
  const items = remaining.slice(0, limit);
  const next = remaining.length > limit ? items.at(-1)?.slug ?? null : null;
  return {
    kind: "projects", observed_at: page.observed_at, projects: items,
    count: items.length, total: rows.length, next_cursor: next,
    sources: page.sources,
  } as SpaceIndexPage;
}

const SPACE_ID = /^[A-Za-z0-9._~-]{1,128}$/;

/** `/api/space/:kind/:id[?scope=identity]`: one Space object page. */
export async function spaceResourcePage(
  reader: OcReader,
  principal: ViewPrincipal,
  kind: SpaceResourceKind,
  id: string,
  scope?: "identity",
): Promise<ResourcePage> {
  if (!SPACE_ID.test(id)) throw rejected(404, "not_found");
  const projectResource = kind === "project";
  const identityOnly = projectResource && scope === "identity";
  const value = await readAuthorityResources(reader, principal, spaceObjectResources(kind));
  const page = resourcePageOf(value, kind, id);
  if (projectResource && !identityOnly) {
    let graph: unknown = null;
    let taskCounts: { running: number; blocked: number; ready: number } | null = null;
    try {
      const encoded = encodeURIComponent(id);
      const [intentValue, runningValue, blockedValue, readyValue, todoValue] = await Promise.all([
        reader.get(`/v1/project-intent/graph?project=${encoded}`),
        ...["running", "blocked", "ready", "todo"].map((status) => reader.get(
          `/v1/work/board?project=${encoded}&status=${status}&limit=1`,
        ).catch((error) => (statusOf(error) === 404 ? null : Promise.reject(error)))),
      ]);
      graph = intentValue;
      const total = (row: unknown) => row != null && typeof row === "object"
        && !Array.isArray(row) ? Number((row as Record<string, unknown>).total) || 0 : 0;
      taskCounts = {
        running: total(runningValue),
        blocked: total(blockedValue),
        ready: total(readyValue) + total(todoValue),
      };
    } catch (error) {
      if (statusOf(error) !== 404) throw error;
    }
    page.projects = page.projects.map((group) => ({
      ...group,
      projects: group.projects.map((project) => project.slug === id
        ? { ...project, project_intent: graph as typeof project.project_intent,
            ...(taskCounts ?? {}) } as typeof project
        : project),
    }));
  }
  return page;
}
