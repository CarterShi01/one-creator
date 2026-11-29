import { canonicalizeRoute, type RouteParam, type RouteSnapshot } from "./route";

export type FloorplanId =
  | "F1-attention-worklist" | "F2-object-workspace" | "F3-list-object" | "F3-index-reader"
  | "F4-hierarchy-browser" | "F5-dense-operations" | "F6-board-task-object" | "F7-graph-object-detail"
  | "F8-conversation" | "F10-settings-admission"
  /** The resource template (round one): ribbon, collection | object | Review and Activity rail. */
  | "R-resource-page";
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
  ["agent.connections", "R-resource-page", ["v", "agent_view", "machine", "agent", "session"]],
  ["agent.connect", "R-resource-page", ["v", "agent_view"]],
  ["projects.index", "R-resource-page", ["v", "tag", "dim", "group", "q", "obj"]],
  ["projects.overview", "R-resource-page", ["v", "tag", "obj", "path", "doc", "q"]],
  ["projects.types", "R-resource-page", ["v", "project_view", "type_key", "q"]],
  ["team.roles", "R-resource-page", ["v", "q", "group", "method_ref"]],
  ["team.object", "R-resource-page", ["v", "q", "obj", "group", "method_ref"]],
  ["team.market", "R-resource-page", ["v", "team_view", "entry_id", "harness", "q"]],
  ["user.inbox", "F3-list-object", ["v", "user_view", "share"]],
  ["user.sent", "F3-list-object", ["v", "user_view", "draft", "draft_path", "share"]],
  ["user.account", "F10-settings-admission", ["v", "user_view"]],
  ["user.bindings", "F10-settings-admission", ["v", "user_view"]],
  ["work.board", "R-resource-page", ["v", "work_view", "project", "q", "task"]],
  ["work.dag", "R-resource-page", ["v", "work_view", "project", "q", "task", "sel"]],
  ["automation.router", "F10-settings-admission", ["v", "automation_view"]],
  ["automation.messages", "F1-attention-worklist", ["v", "automation_view", "f", "tag", "msg"]],
  ["automation.running", "F5-dense-operations", ["v", "automation_view", "project"]],
  ["automation.schedules", "F5-dense-operations", ["v", "automation_view", "job", "sel", "act"]],
  ["system.overview", "F10-settings-admission", ["v", "system", "settings_view"]],
  ["system.files", "F4-hierarchy-browser", ["v", "system", "path"]],
  ["system.members", "F10-settings-admission", ["v", "system"]],
  ["system.health", "F5-dense-operations", ["v", "system", "health_view", "source"]],
  ["system.architecture", "F4-hierarchy-browser", ["v", "system", "role_surface", "role_ref"]],
  // This application, not the host: its settings, and its connection to the host.
  ["app.settings", "F10-settings-admission", ["v", "settings_view"]],
  ["app.connection", "F10-settings-admission", ["v"]],
] as const;

/**
 * The private browser and phone offer light reading, questions and control,
 * sharing and Account. Their presentation does not grant authorization.
 */
const MOBILE_SURFACES: ReadonlySet<string> = new Set([
  "automation.messages", "automation.running", "work.board", "projects.index", "projects.overview",
  "user.inbox", "user.sent", "user.account", "user.bindings",
]);

const DESKTOP_ONLY_SURFACES: ReadonlySet<string> = new Set([
  "app.settings", "app.connection", "agent.connections", "agent.connect", "projects.types", "team.roles", "team.object", "team.market",
  "work.dag", "automation.router", "automation.schedules",
  "system.overview", "system.files", "system.members", "system.health", "system.architecture",
]);

const supportBySurface: Readonly<Record<string, SupportState>> = Object.fromEntries(
  surfaces.map(([id]) => [id, "complete"]),
);

export const SURFACE_MANIFEST: readonly SurfaceDefinition[] = surfaces.map(([id, floorplan, routeParams]) => ({
  id,
  floorplan,
  routeParams,
  platforms: DESKTOP_ONLY_SURFACES.has(id) ? ["desktop"] : MOBILE_SURFACES.has(id) ? ["desktop", "web", "mobile"] : ["desktop", "web"],
  migration: "migrate",
  support: supportBySurface[id] ?? "pending",
}));

export function surfaceSupportsPlatform(id: string, platform: SurfacePlatform): boolean {
  const definition = SURFACE_MANIFEST.find((surface) => surface.id === id);
  return definition ? definition.platforms.includes(platform) : false;
}

export interface ContextSegment { readonly key: string; readonly value: string; }
export interface DetailIntent { readonly kind: RouteParam; readonly value: string; }
export interface RestorationPolicy { readonly direct: true; readonly refresh: true; readonly history: true; }
export interface SurfaceResolution {
  readonly surfaceId: string;
  readonly floorplan: FloorplanId;
  readonly context: readonly ContextSegment[];
  readonly slots: readonly string[];
  readonly detail?: DetailIntent;
  readonly restoration: RestorationPolicy;
  readonly support: SupportState;
  readonly route: RouteSnapshot;
}

function surfaceId(route: RouteSnapshot): string {
  const p = route.params;
  if (p.v === "automation") {
    if (p.automation_view === "messages") return "automation.messages";
    if (p.automation_view === "running") return "automation.running";
    if (p.automation_view === "schedules") return "automation.schedules";
    return "automation.router";
  }
  if (p.v === "agent") {
    if (p.agent_view === "connect") return "agent.connect";
    return "agent.connections";
  }
  if (p.v === "system") {
    // 运行中心 keeps its system URLs.
    if (p.system === "files") return "system.files";
    if (p.system === "members") return "system.members";
    if (p.system === "health") return "system.health";
    if (p.system === "architecture") return "system.architecture";
    return "system.overview";
  }
  if (p.v === "settings") return "app.settings";
  if (p.v === "connection") return "app.connection";
  if (p.v === "user") {
    if (p.user_view === "sent") return "user.sent";
    if (p.user_view === "account") return "user.account";
    if (p.user_view === "bindings") return "user.bindings";
    return "user.inbox";
  }
  if (!p.v || p.v === "projects") {
    if (p.project_view === "types") return "projects.types";
    if (!p.obj?.startsWith("project:")) return "projects.index";
    return "projects.overview";
  }
  if (p.v === "team") {
    if (p.team_view === "market") return "team.market";
    if (p.obj?.startsWith("role:")) return "team.object";
    return "team.roles";
  }
  if (p.v === "work") {
    if (p.work_view === "dag") return "work.dag";
    return "work.board";
  }
  return "projects.index";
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
  "F10-settings-admission": ["settings", "admission", "receipt"],
  "R-resource-page": ["ribbon", "collection", "object", "rail"],
};

export function resolveSurface(input: string | URL): SurfaceResolution {
  const route = canonicalizeRoute(input).snapshot;
  const id = surfaceId(route);
  const definition = SURFACE_MANIFEST.find((surface) => surface.id === id);
  if (!definition) throw new Error(`Surface manifest is missing ${id}`);
  const context = (["v", "project_view", "user_view", "draft", "agent_view", "automation_view", "obj", "ptab", "team_node", "team_view", "work_view", "system", "knowledge"] as const)
    .flatMap((key) => route.params[key] ? [{ key, value: route.params[key] }] : []);
  const detailKey = (["draft_path", "draft", "share", "entry_id", "type_key", "session", "agent", "machine", "run", "project", "job", "msg", "task", "doc", "promotion", "desk_path", "role_ref", "runtime_resource", "capability", "team_item", "obj"] as const)
    .find((key) => route.params[key]);
  const detail = detailKey ? { kind: detailKey, value: route.params[detailKey]! } : undefined;
  const support = definition.support;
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
