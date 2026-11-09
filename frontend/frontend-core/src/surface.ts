import { canonicalizeRoute, type RouteParam, type RouteSnapshot } from "./route";

export type FloorplanId =
  | "F1-attention-worklist" | "F2-object-workspace" | "F3-list-object" | "F3-index-reader"
  | "F4-hierarchy-browser" | "F5-dense-operations" | "F6-board-task-object" | "F7-graph-object-detail"
  | "F8-conversation" | "F9-embedded-workbench" | "F10-settings-admission";
export type SupportState = "pending" | "skeleton" | "read" | "write-preview" | "complete" | "default-next" | "retired-legacy";
export type MigrationDisposition = "migrate" | "provider" | "redirect" | "retire" | "unknown";

export type SurfacePlatform = "desktop" | "web" | "mobile";
export const SURFACE_PLATFORMS: readonly SurfacePlatform[] = ["desktop", "web", "mobile"];

export interface SurfaceDefinition {
  readonly id: string;
  /** Where this surface is offered. Unsupported platforms show a client handoff notice. */
  readonly platforms: readonly SurfacePlatform[];
  readonly floorplan: FloorplanId;
  readonly routeParams: readonly RouteParam[];
  readonly migration: MigrationDisposition;
  readonly support: SupportState;
}

const surfaces = [
  ["today.attention", "F1-attention-worklist", ["v", "today_view", "act", "f", "mode", "msg"]],
  ["chat.conversation", "F5-dense-operations", ["v", "provider_target"]],
  ["agent.runtime", "F5-dense-operations", ["v", "agent_view"]],
  ["agent.connections", "F5-dense-operations", ["v", "agent_view", "agent"]],
  ["agent.knowledge", "F5-dense-operations", ["v", "agent_view", "agent", "run", "binding"]],
  ["agent.automation.projects", "F5-dense-operations", ["v", "agent_view", "automation_view", "project"]],
  ["agent.automation.schedules", "F3-index-reader", ["v", "agent_view", "automation_view", "job"]],
  ["agent.execution", "F9-embedded-workbench", ["v", "agent_view", "session", "project", "task", "origin", "lane", "entry"]],
  ["space.projects.index", "F3-list-object", ["v", "kind", "tag", "dim", "group", "q", "obj"]],
  ["space.project.overview", "F2-object-workspace", ["v", "kind", "obj", "ptab"]],
  ["space.project.intent-extension", "F4-hierarchy-browser", ["v", "kind", "obj", "extension", "intent"]],
  ["space.project.content", "F3-index-reader", ["v", "kind", "obj", "ptab", "content_view", "path", "doc", "promotion", "q"]],
  ["space.project.work", "F6-board-task-object", ["v", "kind", "obj", "ptab", "work_view", "task", "sel", "q"]],
  ["space.team.roles", "F4-hierarchy-browser", ["v", "kind", "q", "team_node", "team_view", "team_item"]],
  ["space.team.build", "F5-dense-operations", ["v", "kind", "team_area", "team_task"]],
  ["space.team.governance", "F5-dense-operations", ["v", "kind", "team_area", "obj"]],
  ["space.team.learning", "F5-dense-operations", ["v", "kind", "team_area"]],
  ["space.team.object", "F2-object-workspace", ["v", "kind", "obj"]],
  ["space.architecture", "F4-hierarchy-browser", ["v", "kind", "role_surface", "role_ref"]],
  ["notebook", "F3-index-reader", ["v", "notebook", "note"]],
  ["system.connections", "F10-settings-admission", ["v", "system", "connection_view"]],
  ["system.integrations", "F4-hierarchy-browser", ["v", "system", "capability"]],
  ["system.health", "F5-dense-operations", ["v", "system", "health_view", "source"]],
  ["system.infrastructure", "F5-dense-operations", ["v", "system", "axis", "q", "bucket", "obj"]],
] as const;

/**
 * Surfaces offered by the `/m` mobile app (messages, external Agent chat and
 * work). Every surface is offered on desktop and web; the product narrows
 * these lists later without touching routing.
 */
const MOBILE_SURFACES: ReadonlySet<string> = new Set([
  "today.attention", "chat.conversation", "agent.runtime", "agent.execution",
]);

const supportBySurface: Readonly<Record<string, SupportState>> = Object.fromEntries(
  surfaces.map(([id]) => [id, "complete"]),
);

export const SURFACE_MANIFEST: readonly SurfaceDefinition[] = surfaces.map(([id, floorplan, routeParams]) => ({
  id,
  floorplan,
  routeParams,
  platforms: MOBILE_SURFACES.has(id) ? ["desktop", "web", "mobile"] : ["desktop", "web"],
  migration: id === "agent.execution" ? "provider" : "migrate",
  support: supportBySurface[id] ?? "pending",
}));

export function surfaceSupportsPlatform(id: string, platform: SurfacePlatform): boolean {
  const definition = SURFACE_MANIFEST.find((surface) => surface.id === id);
  return definition ? definition.platforms.includes(platform) : false;
}

export interface ContextSegment { readonly key: string; readonly value: string; }
export interface DetailIntent { readonly kind: RouteParam; readonly value: string; }
export interface RestorationPolicy { readonly direct: true; readonly refresh: true; readonly history: true; }
export interface PlatformCapabilities { readonly embeddedWorkbench?: boolean; }
export interface SurfaceResolution {
  readonly surfaceId: string;
  readonly floorplan: FloorplanId;
  readonly context: readonly ContextSegment[];
  readonly slots: readonly string[];
  readonly detail?: DetailIntent;
  readonly restoration: RestorationPolicy;
  readonly support: SupportState | "unavailable";
  readonly route: RouteSnapshot;
}

function surfaceId(route: RouteSnapshot): string {
  const p = route.params;
  if (!p.v) return "today.attention";
  if (p.v === "chat") return "chat.conversation";
  if (p.v === "agent") {
    if (p.agent_view === "connections") return "agent.connections";
    if (p.agent_view === "knowledge") return "agent.knowledge";
    if (p.agent_view === "automation") return p.automation_view === "schedules" ? "agent.automation.schedules" : "agent.automation.projects";
    if (p.agent_view === "execution") return "agent.execution";
    return "agent.runtime";
  }
  if (p.v === "notebook") return "notebook";
  if (p.v === "onboarding") {
    if (p.system === "health") return "system.health";
    if (p.system === "infra") return "system.infrastructure";
    if (p.system === "integrations") return "system.integrations";
    return "system.connections";
  }
  if (p.v === "map") {
    if (p.kind === "projects") {
      if (!p.obj?.startsWith("project:")) return "space.projects.index";
      if (p.extension === "intent") return "space.project.intent-extension";
      if (p.ptab === "content") return "space.project.content";
      if (p.ptab === "work") return "space.project.work";
      return "space.project.overview";
    }
    if (p.kind === "team") {
      if (p.obj) return "space.team.object";
      if (p.team_area === "build") return "space.team.build";
      if (p.team_area === "governance") return "space.team.governance";
      if (p.team_area === "learning") return "space.team.learning";
      return "space.team.roles";
    }
    if (p.kind === "architecture") return "space.architecture";
  }
  return "today.attention";
}

const slotsByFloorplan: Record<FloorplanId, readonly string[]> = {
  "F1-attention-worklist": ["summary", "worklist", "detail"],
  "F2-object-workspace": ["identity", "main", "evidence"],
  "F3-list-object": ["filters", "list", "detail"],
  "F3-index-reader": ["index", "reader"],
  "F4-hierarchy-browser": ["tree", "content", "detail"],
  "F5-dense-operations": ["status", "controls", "table", "detail"],
  "F6-board-task-object": ["board", "task", "execution"],
  "F7-graph-object-detail": ["graph", "object", "detail"],
  "F8-conversation": ["sessions", "conversation", "composer", "context"],
  "F9-embedded-workbench": ["context", "provider", "fallback"],
  "F10-settings-admission": ["settings", "admission", "receipt"],
};

export function resolveSurface(input: string | URL, capabilities: PlatformCapabilities = {}): SurfaceResolution {
  const route = canonicalizeRoute(input).snapshot;
  const id = surfaceId(route);
  const definition = SURFACE_MANIFEST.find((surface) => surface.id === id);
  if (!definition) throw new Error(`Surface manifest is missing ${id}`);
  const context = (["v", "agent_view", "automation_view", "kind", "obj", "ptab", "team_area", "team_node", "team_view", "system", "knowledge"] as const)
    .flatMap((key) => route.params[key] ? [{ key, value: route.params[key] }] : []);
  const detailKey = (["session", "agent", "run", "binding", "project", "job", "task", "intent", "doc", "promotion", "note", "desk_path", "role_ref", "runtime_resource", "capability", "team_item", "obj"] as const)
    .find((key) => route.params[key]);
  const detail = detailKey ? { kind: detailKey, value: route.params[detailKey]! } : undefined;
  const support = id === "agent.execution" && capabilities.embeddedWorkbench === false ? "unavailable" : definition.support;
  return {
    surfaceId: id,
    floorplan: definition.floorplan,
    context,
    slots: slotsByFloorplan[definition.floorplan],
    ...(detail ? { detail } : {}),
    restoration: { direct: true, refresh: true, history: true },
    support,
    route,
  };
}

export function validateSurfaceManifest(manifest: readonly SurfaceDefinition[]): readonly string[] {
  const errors: string[] = [];
  const ids = new Set<string>();
  for (const surface of manifest) {
    if (ids.has(surface.id)) errors.push(`duplicate Surface id: ${surface.id}`);
    ids.add(surface.id);
    if (!surface.routeParams.includes("v")) errors.push(`${surface.id}: routeParams must include v`);
    if (!surface.platforms.length) errors.push(`${surface.id}: platforms must not be empty`);
    for (const platform of surface.platforms) {
      if (!SURFACE_PLATFORMS.includes(platform)) errors.push(`${surface.id}: unknown platform ${platform}`);
    }
  }
  return errors;
}
