/**
 * Space / Today / System pages composed from several `/v1` reads.
 * Ported from the Panel routes `/api/space*`, `/api/overview`,
 * `/api/automation`, `/api/system/status`, `/api/create/options`.
 */
import type { CreateOptions, ResourcePage,
  SpaceIndexPage, SpacePage, SystemPage } from "@oc/contract/experience";
import type { AuthorityReadSet } from "@oc/contract/authority-read";
import { assembleAuthorityReadSet, spaceObjectResources, type ExperienceResource, type SpaceResourceKind } from "./assemble";
import { createOptionsOf, resourcePageOf, spacePageOf, systemPageOf } from "./experience";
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


export async function spacePage(reader: OcReader, principal: ViewPrincipal): Promise<SpacePage> {
  return spacePageOf(await readAuthorityResources(reader, principal,
    ["projects", "team", "team_resources", "team_drafts"]));
}

export async function systemStatusPage(reader: OcReader, principal: ViewPrincipal): Promise<SystemPage> {
  return systemPageOf(await readAuthorityResources(reader, principal, ["storage"]));
}

export async function createOptions(reader: OcReader, principal: ViewPrincipal): Promise<CreateOptions> {
  return createOptionsOf(await readAuthorityResources(reader, principal, ["projects", "team", "team_resources"]));
}

export interface SpaceIndexQuery {
  readonly kind: string;
  readonly tag?: string;
  readonly q?: string;
}

/** The whole filtered, slug-ordered Project index; one person's Projects fit one read. */
export async function spaceIndexPage(reader: OcReader, principal: ViewPrincipal, input: SpaceIndexQuery): Promise<SpaceIndexPage> {
  const tag = input.tag ?? "";
  const query = (input.q ?? "").trim().toLocaleLowerCase();
  if (input.kind !== "projects" || tag.length > 64 || query.length > 200) {
    throw rejected(400, "invalid_space_index_query");
  }
  const value = await readAuthorityResources(reader, principal, ["projects"]);
  const projectSource = value.sources.projects;
  // The collection is an authority index: an unavailable Project source is
  // not evidence that this person has zero Projects.  Rejecting keeps the
  // query retryable and prevents a transient 401/timeout/503 from becoming a
  // durable, misleading empty state in the desktop cache.
  if (!projectSource?.ok) {
    throw rejected(503, "project_source_unavailable", projectSource?.error ?? "not_found");
  }
  const page = spacePageOf(value);
  const sourceRows = page.projects.flatMap((group) => group.projects);
  const rows = sourceRows.filter((row) => {
    const values = row as unknown as Record<string, unknown>;
    return (!tag || row.tags.includes(tag))
      && (!query || `${values.title ?? ""} ${values.slug ?? ""} ${values.description ?? ""} ${row.tags.join(" ")}`.toLocaleLowerCase().includes(query));
  }).sort((left, right) => left.slug.localeCompare(right.slug));
  return {
    kind: "projects", observed_at: page.observed_at, projects: rows,
    count: rows.length, total: rows.length,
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
    let taskCounts: { running: number; blocked: number; ready: number; todo: number } | null = null;
    try {
      const encoded = encodeURIComponent(id);
      const [runningValue, blockedValue, readyValue, todoValue] = await Promise.all(
        ["running", "blocked", "ready", "todo"].map((status) => reader.get(
          // Every Task of the Project, not only Root affairs: the labels count Tasks.
          `/v1/work/board?project=${encoded}&status=${status}&limit=1&level=all`,
        ).catch((error) => (statusOf(error) === 404 ? null : Promise.reject(error)))),
      );
      const total = (row: unknown) => row != null && typeof row === "object"
        && !Array.isArray(row) ? Number((row as Record<string, unknown>).total) || 0 : 0;
      taskCounts = {
        running: total(runningValue),
        blocked: total(blockedValue),
        ready: total(readyValue),
        todo: total(todoValue),
      };
    } catch (error) {
      if (statusOf(error) !== 404) throw error;
    }
    page.projects = page.projects.map((group) => ({
      ...group,
      projects: group.projects.map((project) => project.slug === id
        ? { ...project, ...(taskCounts ?? {}) } as typeof project
        : project),
    }));
  }
  return page;
}
