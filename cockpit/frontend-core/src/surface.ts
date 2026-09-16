import { canonicalizeRoute, type RouteParam, type RouteSnapshot } from "./route";

export type FloorplanId =
  | "F1-attention-worklist" | "F2-object-workspace" | "F3-list-object" | "F3-index-reader"
  | "F4-hierarchy-browser" | "F5-dense-operations" | "F6-board-task-object" | "F7-graph-object-detail"
  | "F8-conversation" | "F9-embedded-workbench" | "F10-settings-admission";
export type SupportState = "pending" | "skeleton" | "read" | "write-preview" | "complete" | "default-next" | "retired-legacy";
export type MigrationDisposition = "migrate" | "provider" | "redirect" | "retire" | "unknown";

export interface SurfaceDefinition {
  readonly id: string;
  readonly floorplan: FloorplanId;
  readonly routeParams: readonly RouteParam[];
  readonly migration: MigrationDisposition;
  readonly support: SupportState;
}

const surfaces = [
  ["today.attention", "F1-attention-worklist", ["v", "today_view", "act", "f", "mode", "msg"]],
  ["assistant.chat", "F8-conversation", ["v", "assistant", "assistant_session", "assistant_target"]],
  ["assistant.automation", "F3-index-reader", ["v", "assistant", "job"]],
  ["assistant.capabilities", "F4-hierarchy-browser", ["v", "assistant", "capability"]],
  ["workbench.center", "F5-dense-operations", ["v", "workbench", "runtime_view", "runtime_resource"]],
  ["workbench.execution", "F9-embedded-workbench", ["v", "workbench", "session", "project", "task", "origin", "lane", "entry"]],
  ["space.goals.index", "F3-list-object", ["v", "kind", "area", "q", "f", "obj"]],
  ["space.goal.object", "F2-object-workspace", ["v", "kind", "area", "q", "f", "obj"]],
  ["space.projects.index", "F3-list-object", ["v", "kind", "dim", "group", "q", "obj"]],
  ["space.project.overview", "F2-object-workspace", ["v", "kind", "obj", "ptab"]],
  ["space.project.intent", "F4-hierarchy-browser", ["v", "kind", "obj", "ptab", "intent"]],
  ["space.project.memory", "F3-index-reader", ["v", "kind", "obj", "ptab", "doc"]],
  ["space.project.documents", "F3-index-reader", ["v", "kind", "obj", "ptab", "genre", "path", "doc"]],
  ["space.project.knowledge", "F3-index-reader", ["v", "kind", "obj", "ptab", "promotion"]],
  ["space.project.tasks", "F6-board-task-object", ["v", "kind", "obj", "ptab", "task"]],
  ["space.tasks", "F6-board-task-object", ["v", "kind", "task_view", "q", "project", "task", "task_project", "task_scope", "sel"]],
  ["space.team.panorama", "F7-graph-object-detail", ["v", "kind", "lens", "q", "team_node", "obj"]],
  ["space.team.build", "F5-dense-operations", ["v", "kind", "lens", "team_task"]],
  ["space.team.review", "F5-dense-operations", ["v", "kind", "lens", "obj"]],
  ["space.team.run", "F5-dense-operations", ["v", "kind", "lens"]],
  ["space.team.object", "F2-object-workspace", ["v", "kind", "obj"]],
  ["space.memory", "F3-index-reader", ["v", "kind", "memory_view", "project", "root", "task", "doc", "q"]],
  ["space.architecture", "F4-hierarchy-browser", ["v", "kind", "role_surface", "role_ref"]],
  ["knowledge.files", "F4-hierarchy-browser", ["v", "knowledge", "desk_path"]],
  ["knowledge.notebook", "F8-conversation", ["v", "knowledge", "notebook", "notebook_session", "note"]],
  ["system.connections", "F10-settings-admission", ["v", "system", "connection_view"]],
  ["system.health", "F5-dense-operations", ["v", "system", "health_view", "source"]],
  ["system.infrastructure", "F5-dense-operations", ["v", "system", "axis", "q", "bucket", "obj"]],
] as const;

const supportBySurface: Readonly<Record<string, SupportState>> = Object.fromEntries(
  surfaces.map(([id]) => [id, "complete"]),
);

export const SURFACE_MANIFEST: readonly SurfaceDefinition[] = surfaces.map(([id, floorplan, routeParams]) => ({
  id,
  floorplan,
  routeParams,
  migration: id === "workbench.execution" ? "provider" : "migrate",
  support: supportBySurface[id] ?? "pending",
}));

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
  if (p.v === "assistant") {
    if (p.assistant === "automation") return "assistant.automation";
    if (p.assistant === "capabilities") return "assistant.capabilities";
    return "assistant.chat";
  }
  if (p.v === "workbench") return p.workbench === "execution" ? "workbench.execution" : "workbench.center";
  if (p.v === "memory") return p.knowledge === "notebook" ? "knowledge.notebook" : "knowledge.files";
  if (p.v === "onboarding") {
    if (p.system === "health") return "system.health";
    if (p.system === "infra") return "system.infrastructure";
    return "system.connections";
  }
  if (p.v === "map") {
    if (p.kind === "goals") return p.obj?.startsWith("goal:") ? "space.goal.object" : "space.goals.index";
    if (p.kind === "tasks") return "space.tasks";
    if (p.kind === "projects") {
      if (!p.obj?.startsWith("project:")) return "space.projects.index";
      if (p.ptab === "intent") return "space.project.intent";
      if (p.ptab === "memory") return "space.project.memory";
      if (p.ptab === "documents") return "space.project.documents";
      if (p.ptab === "knowledge") return "space.project.knowledge";
      if (p.ptab === "work") return "space.project.tasks";
      return "space.project.overview";
    }
    if (p.kind === "team") {
      if (p.obj) return "space.team.object";
      if (p.lens === "build") return "space.team.build";
      if (p.lens === "review") return "space.team.review";
      if (p.lens === "run") return "space.team.run";
      return "space.team.panorama";
    }
    if (p.kind === "memory") return "space.memory";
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
  const context = (["v", "kind", "obj", "ptab", "lens", "system", "knowledge"] as const)
    .flatMap((key) => route.params[key] ? [{ key, value: route.params[key] }] : []);
  const detailKey = (["task", "intent", "doc", "promotion", "note", "desk_path", "role_ref", "runtime_resource", "capability", "obj"] as const)
    .find((key) => route.params[key]);
  const detail = detailKey ? { kind: detailKey, value: route.params[detailKey]! } : undefined;
  const support = id === "workbench.execution" && capabilities.embeddedWorkbench === false ? "unavailable" : definition.support;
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
  }
  return errors;
}
