// Legacy-only parameters (workbench, runtime_view, runtime_resource, automation_view,
// session, origin, lane, entry, extension, intent, binding, provider_target) stay
// parseable so that old links can be rewritten.
export const ROUTE_PARAM_ORDER = [
  "v", "assistant", "assistant_target", "provider_target", "agent_view", "automation_view", "agent", "run", "binding", "job", "capability", "workbench", "session", "project", "task", "task_project", "task_scope", "origin", "lane", "entry",
  "kind", "tag", "obj", "dim", "group", "q", "ptab", "content_view", "work_view", "extension", "task_view", "intent", "doc", "promotion", "root", "path", "today_view", "act", "f", "mode", "msg",
  "lens", "team_area", "division", "team_node", "team_view", "team_item", "team_task", "axis", "bucket", "knowledge", "system", "source",
  "desk_path", "health_view", "connection_view", "role_surface", "role_ref", "runtime_view", "runtime_resource", "seed", "sel", "surface",
] as const;

export type RouteParam = (typeof ROUTE_PARAM_ORDER)[number];
export type HistoryPolicy = "push" | "replace" | "client-persist-only";
export type RoutePatch = Partial<Record<RouteParam, string | null>>;

export const ROUTE_HISTORY_POLICY: Readonly<Record<RouteParam, Exclude<HistoryPolicy, "client-persist-only">>> = {
  v: "push", assistant: "replace", assistant_target: "replace", provider_target: "replace", agent_view: "replace", automation_view: "replace", agent: "push", run: "push", binding: "push", job: "push", capability: "push", workbench: "replace", session: "push",
  project: "push", task: "push", task_project: "replace", task_scope: "replace", origin: "replace", lane: "replace", entry: "replace", kind: "replace", tag: "replace", obj: "push",
  dim: "replace", group: "replace", q: "replace", ptab: "replace", content_view: "replace", work_view: "replace", extension: "replace", task_view: "replace", intent: "push", doc: "push", promotion: "push", root: "push", path: "push", today_view: "replace", act: "replace",
  f: "replace", mode: "replace", msg: "push", lens: "replace", team_area: "replace", division: "replace",
  team_node: "replace", team_view: "replace", team_item: "push", team_task: "push", axis: "replace", bucket: "replace", knowledge: "replace", system: "replace",
  source: "push", desk_path: "push", health_view: "replace", connection_view: "push", role_surface: "replace", role_ref: "push", runtime_view: "replace", runtime_resource: "push",
  seed: "replace", sel: "replace", surface: "replace",
};

export interface RouteSnapshot {
  readonly pathname: string;
  readonly params: Readonly<Partial<Record<RouteParam, string>>>;
  readonly hash: string;
}

export interface CanonicalRoute {
  readonly snapshot: RouteSnapshot;
  readonly href: string;
  readonly changed: boolean;
  readonly history: "none" | "replace";
}

const knownParams = new Set<string>(ROUTE_PARAM_ORDER);

function asUrl(input: string | URL): URL {
  return input instanceof URL ? new URL(input.href) : new URL(input, "https://cockpit.invalid");
}

export function parseRoute(input: string | URL): RouteSnapshot {
  const url = asUrl(input);
  const params: Partial<Record<RouteParam, string>> = {};
  for (const [key, value] of url.searchParams) {
    if (knownParams.has(key)) params[key as RouteParam] = value;
  }
  return { pathname: url.pathname || "/", params, hash: url.hash };
}

function surfaceParamKeys(params: Partial<Record<RouteParam, string>>): readonly RouteParam[] {
  const v = params.v ?? "home";
  if (v === "home") return ["v"];
  if (v === "automation") {
    if (params.automation_view === "messages") return ["v", "automation_view", "f", "tag", "msg"];
    if (params.automation_view === "running") return ["v", "automation_view", "project"];
    if (params.automation_view === "schedules") return ["v", "automation_view", "job"];
    return ["v", "automation_view"];
  }
  if (v === "agent") {
    if (params.agent_view === "knowledge") return ["v", "agent_view", "agent", "run"];
    return ["v", "agent_view", "agent"];
  }
  if (v === "projects") return ["v", "tag", "obj", "dim", "group", "q", "ptab", "content_view", "doc", "promotion", "path"];
  if (v === "team") return ["v", "team_area", "q", "division", "team_node", "team_view", "team_item", "team_task", "obj"];
  if (v === "work") return ["v", "work_view", "project", "q", "task", "sel"];
  if (v === "onboarding") return params.system === "infra"
    ? ["v", "system", "axis", "q", "bucket", "obj"]
    : params.system === "health" ? ["v", "system", "source", "health_view"]
    : params.system === "integrations" ? ["v", "system", "capability"]
    : params.system === "files" ? ["v", "system", "path"]
    : params.system === "architecture" ? ["v", "system", "role_surface", "role_ref"]
    : ["v", "system", "connection_view"];
  return ["v"];
}

/**
 * Old link forms keep working. Historical aliases are first normalized to the
 * retired `v=map&kind=*` / `v=chat` forms (the order these rules were written
 * in), then `retiredViews` moves them to the current top-level views
 * (ADR 0161: Agent · 项目 · 团队 · 工作 · 自动化 · 系统). The 消息 home became
 * 自动化 › 消息; running work, machines and schedules moved under 自动化 too.
 */
function migrateAliases(params: Partial<Record<RouteParam, string>>): void {
  if (params.assistant_target) {
    if (!params.provider_target) params.provider_target = params.assistant_target;
    delete params.assistant_target;
  }
  if (!params.v && params.today_view === "connections") {
    params.v = "onboarding";
    params.system = "integrations";
    delete params.today_view;
  }
  if (params.v === "assistant") {
    if (params.assistant === "automation") {
      params.v = "automation";
      params.automation_view = "schedules";
    }
    else if (params.assistant === "capabilities") {
      params.v = "onboarding";
      params.system = "integrations";
    } else params.v = "chat";
    delete params.assistant;
  }
  switch (params.v) {
    case "act":
      params.v = "chat";
      break;
    case "cron":
      params.v = "automation";
      params.automation_view = "schedules";
      break;
    case "runtime-center":
      params.v = "agent";
      if (params.runtime_resource) {
        params.agent_view = "connections";
        params.agent = params.runtime_resource;
        delete params.runtime_resource;
      }
      break;
    case "runtime":
      // The embedded execution workbench left the product; its links land on
      // the list of running work.
      params.v = "automation";
      params.automation_view = "running";
      delete params.agent_view;
      break;
    case "goals":
    case "projects":
    case "team":
    case "infra":
      // `projects` and `team` are current views again; passing them through
      // the retired map form applies the same legacy rewrites to both.
      params.kind = params.v;
      params.v = "map";
      break;
    case "notebook":
      // Notebook left the product; its old links land on the home page.
      delete params.v;
      break;
    case "desk":
      params.v = "map";
      params.kind = "projects";
      params.tag = "memory";
      break;
    case "storage":
      params.v = "onboarding";
      params.system = "health";
      break;
  }
  if (params.v === "workbench") {
    params.v = "agent";
    if (params.workbench === "execution") {
      params.v = "automation";
      params.automation_view = "running";
      delete params.agent_view;
    }
    else if (params.runtime_view === "schedules") {
      params.v = "automation";
      params.automation_view = "schedules";
      delete params.agent_view;
    }
    else if (params.runtime_view === "resources" || params.runtime_resource) {
      params.agent_view = "connections";
      if (params.runtime_resource) params.agent = params.runtime_resource;
    }
    delete params.workbench;
    delete params.runtime_view;
    delete params.runtime_resource;
  }
  if (!params.v && (params.msg || params.today_view)) {
    // The 消息 home became 自动化: its direction tab is part of the router's
    // definition, every other tab is the one message list.
    params.v = "automation";
    params.automation_view = params.today_view === "direction" ? "router" : "messages";
    delete params.today_view;
    delete params.act;
    delete params.f;
    delete params.mode;
  }
  if (params.v === "agent") {
    // Running work, machines and schedules moved from Agent to 自动化.
    const moved = { runtime: "running", execution: "running", dispatch: "running", autopilot: "running", automation: "schedules" }[params.agent_view ?? ""];
    if (moved) {
      params.v = "automation";
      params.automation_view = moved;
      delete params.agent_view;
    }
  }
  if (params.v === "work" && params.work_view === "dispatch") {
    // Task dispatch is one section of 自动化 › 执行.
    params.v = "automation";
    params.automation_view = "running";
    delete params.work_view;
  }
  if (params.v === "onboarding" && params.system === "connections") {
    delete params.system;
    params.connection_view ??= "programs";
  }
  if (params.v === "onboarding" && !params.system && (!params.connection_view || ["machines", "add"].includes(params.connection_view))) {
    params.v = "agent";
    params.agent_view = "connections";
    delete params.connection_view;
  }
  if (params.v === "map" && params.kind === "team" && ["health", "governance", "drafts"].includes(params.lens ?? "")) {
    params.lens = "review";
  }
  if (params.v === "map" && params.kind === "team") {
    const legacyArea = { panorama: "roles", build: "build", review: "governance", run: "roles" }[params.lens ?? ""];
    if (legacyArea) params.team_area = legacyArea;
    delete params.lens;
    if (params.obj?.startsWith("skill:") || params.obj?.startsWith("tool:")) {
      params.team_item = params.obj;
      params.team_view = params.obj.startsWith("skill:") ? "skills" : "tools";
      delete params.obj;
    }
  }
  if (params.v === "map" && params.kind === "goals") {
    params.kind = "projects";
    params.tag = "goal";
    if (params.obj?.startsWith("goal:")) params.obj = `project:${params.obj.slice(5)}`;
  }
  if (params.v === "map" && params.kind === "memory") {
    params.kind = "projects";
    const recordPrefix = `memory://project/${params.project ?? ""}/tasks/`;
    const taskRecord = params.project && params.doc?.startsWith(recordPrefix)
      ? /^([0-9]+)\//.exec(params.doc.slice(recordPrefix.length)) : null;
    if (taskRecord) {
      // Task context moved to Work (`work://task/{id}/context`); open the Task there.
      params.v = "work";
      params.work_view = "dag";
      params.task = taskRecord[1]!;
      delete params.kind;
      delete params.doc;
      delete params.root;
    } else if (params.project && params.doc) {
      params.obj = `project:${params.project}`;
      params.ptab = "content";
      delete params.task;
      delete params.root;
      delete params.project;
    } else {
      params.tag = "memory";
      delete params.doc;
    }
  }
  if (params.v === "map" && params.kind === "tasks") {
    // The cross-project Task list is the Work page; its project filter is optional.
    const project = params.project ?? params.task_project;
    params.v = "work";
    delete params.kind;
    if (project) params.project = project;
    if (params.task_view === "dag") params.work_view = "dag";
    delete params.task_project;
    delete params.task_scope;
    delete params.task_view;
  }
  if (params.v === "map" && params.kind === "projects") {
    if (["memory", "documents", "resources"].includes(params.ptab ?? "")) params.ptab = "content";
    if (params.ptab === "knowledge") {
      params.ptab = "content";
      params.content_view = "review";
    }
    // The Project Intent tab left the product; its old links land on the overview.
    if (params.ptab === "intent") delete params.ptab;
  }
  if (params.v === "memory") {
    // Notebook left the product; its old links land on the home page.
    if (params.knowledge === "notebook") delete params.v;
    else {
      params.v = "map";
      params.kind = "projects";
      params.tag = "memory";
      delete params.doc;
    }
    delete params.knowledge;
  }
  if (params.v === "map" && params.kind === "infra") {
    params.v = "onboarding";
    params.system = "infra";
    delete params.kind;
  }
  if (params.v === "onboarding" && params.system === "map") params.system = "architecture";
  retiredViews(params);
}

/** `v=map&kind=*` and `v=chat` left the product; move them to the current views. */
function retiredViews(params: Partial<Record<RouteParam, string>>): void {
  // The 外部 Agent page (agent_view=providers) was removed; its old links,
  // including the retired chat forms, land on Agent.
  if (params.v === "chat") {
    params.v = "agent";
    delete params.agent_view;
    return;
  }
  if (params.v !== "map") return;
  const kind = params.kind ?? "projects";
  delete params.kind;
  if (kind === "team") {
    params.v = "team";
    return;
  }
  if (kind === "architecture") {
    params.v = "onboarding";
    params.system = "architecture";
    return;
  }
  if (params.ptab === "work") {
    // The project page's work tab became the Work page filtered by that project.
    params.v = "work";
    const project = params.obj?.startsWith("project:") ? params.obj.slice("project:".length) : "";
    if (project) params.project = project;
    else delete params.project;
    for (const key of ["obj", "ptab", "tag", "dim", "group", "extension", "intent", "doc", "promotion", "path", "content_view"] as const) delete params[key];
    return;
  }
  params.v = "projects";
  delete params.project;
}

function applyDefaults(params: Partial<Record<RouteParam, string>>): void {
  // 项目 is the home. An address with no view, or an unknown one, opens the
  // project index and keeps its short form; `v=projects` stays the explicit one.
  const acceptedViews = new Set(["home", "agent", "projects", "team", "work", "automation", "onboarding"]);
  if (!acceptedViews.has(params.v ?? "home")) params.v = "home";
  if (params.v === "home") delete params.v;
  if (params.v === "automation") {
    if (!new Set(["router", "messages", "running", "schedules"]).has(params.automation_view ?? "router")) params.automation_view = "router";
    if ((params.automation_view ?? "router") === "router") delete params.automation_view;
    if (params.automation_view === "messages") {
      if (!new Set(["you", "router", "work", "done", "all"]).has(params.f ?? "you")) delete params.f;
      if ((params.f ?? "you") === "you") delete params.f;
      // `tag` is the message type the list is narrowed to.
      if (params.tag !== undefined && !/^[a-z][a-z0-9-]{0,39}$/.test(params.tag)) delete params.tag;
    }
    if (params.automation_view === "running" && params.project !== undefined
      && !/^(none|[A-Za-z0-9._~-]{1,128})$/.test(params.project)) delete params.project;
  }
  if (params.v === "agent") {
    if (!new Set(["connections", "knowledge"]).has(params.agent_view ?? "connections")) params.agent_view = "connections";
    if ((params.agent_view ?? "connections") === "connections") delete params.agent_view;
  }
  if (params.v === "team") {
    // 能力优化 (team_area=learning) was removed in 2026-11; old links land on the roster.
    if (!new Set(["roles", "build", "governance"]).has(params.team_area ?? "roles")) delete params.team_area;
    if ((params.team_area ?? "roles") === "roles") delete params.team_area;
    if ((params.team_area ?? "roles") !== "roles") {
      delete params.team_node;
      delete params.team_view;
      delete params.team_item;
      delete params.q;
    } else {
      if (!new Set(["overview", "skills", "mcp", "tools"]).has(params.team_view ?? "overview")) delete params.team_view;
      if ((params.team_view ?? "overview") === "overview") delete params.team_view;
      if ((params.team_view ?? "overview") === "overview") delete params.team_item;
    }
    if ((params.team_area ?? "roles") !== "build") delete params.team_task;
    delete params.lens;
  }
  if (params.v === "projects") {
    if (params.dim === "category") delete params.dim;
    if (!new Set(["overview", "content"]).has(params.ptab ?? "overview")) delete params.ptab;
    if ((params.ptab ?? "overview") === "overview") delete params.ptab;
    if (params.ptab !== "content") delete params.content_view;
    else if (!new Set(["library", "documents", "review"]).has(params.content_view ?? "library")) delete params.content_view;
    if ((params.content_view ?? "library") === "library") delete params.content_view;
    // The Project Intent tab (`extension=intent`) left the product in round one;
    // its old links land on the project overview.
    if (params.extension === "intent") {
      delete params.ptab;
      delete params.content_view;
      delete params.doc;
      delete params.promotion;
      delete params.path;
    }
    delete params.extension;
    delete params.intent;
    if (params.ptab !== "content") {
      delete params.doc;
      delete params.promotion;
      delete params.path;
    }
    if (!params.obj) {
      delete params.ptab;
      delete params.content_view;
      delete params.doc;
      delete params.promotion;
      delete params.path;
    }
  }
  if (params.v === "work") {
    if (params.project !== undefined && !/^(none|[A-Za-z0-9._~-]{1,128})$/.test(params.project)) delete params.project;
    if (!new Set(["board", "dag", "automation"]).has(params.work_view ?? "board")) delete params.work_view;
    // The automation note lives in one Project's resources; it needs a real Project filter.
    if (params.work_view === "automation" && (!params.project || params.project === "none")) delete params.work_view;
    if ((params.work_view ?? "board") === "board") delete params.work_view;
    if (params.task !== undefined && !/^[0-9]+$/.test(params.task)) delete params.task;
    if (params.sel !== undefined && !/^[0-9]+$/.test(params.sel)) delete params.sel;
    if (params.work_view !== "dag") delete params.sel;
    if (params.work_view === "automation") {
      delete params.task;
      delete params.q;
    }
  }
  if (params.v === "onboarding") {
    if (!new Set(["connections", "integrations", "health", "infra", "files", "architecture"]).has(params.system ?? "connections")) delete params.system;
    if (!params.system && !new Set(["programs", "external-tools", "members", "address", "update"]).has(params.connection_view ?? "")) params.connection_view = "programs";
    if (params.system === "health") {
      if (!new Set(["sources", "storage"]).has(params.health_view ?? "sources")) params.health_view = "sources";
      if ((params.health_view ?? "sources") === "sources") delete params.health_view;
    }
    if (params.system === "infra" && (params.axis ?? "bucket") === "bucket") delete params.axis;
    if (params.system === "files" && params.path !== undefined) {
      const path = params.path.replace(/^\/+|\/+$/g, "");
      if (!path || path.split("/").some((part) => part === "" || part === "." || part === "..")) delete params.path;
      else params.path = path;
    }
    if (params.system === "architecture") {
      if (!new Set(["architecture", "runtime"]).has(params.role_surface ?? "architecture")) params.role_surface = "architecture";
      if ((params.role_surface ?? "architecture") === "architecture") delete params.role_surface;
    }
  }
}

export function formatRoute(snapshot: RouteSnapshot): string {
  const search = new URLSearchParams();
  const surfaceOrder = surfaceParamKeys({ ...snapshot.params });
  const orderedKeys = [...surfaceOrder, ...ROUTE_PARAM_ORDER.filter((key) => !surfaceOrder.includes(key))];
  for (const key of orderedKeys) {
    const value = snapshot.params[key];
    if (value) search.set(key, value);
  }
  const query = search.toString();
  return `${snapshot.pathname}${query ? `?${query}` : ""}${snapshot.hash}`;
}

export function canonicalizeRoute(input: string | URL): CanonicalRoute {
  const original = parseRoute(input);
  const params = { ...original.params };
  migrateAliases(params);
  applyDefaults(params);
  const allowed = new Set<RouteParam>(surfaceParamKeys(params));
  // Presentation is orthogonal to domain routes and never changes authority.
  if (params.surface === "desktop") allowed.add("surface");
  for (const key of ROUTE_PARAM_ORDER) if (!allowed.has(key)) delete params[key];
  const snapshot: RouteSnapshot = { ...original, params };
  const href = formatRoute(snapshot);
  const originalHref = `${original.pathname}${asUrl(input).search}${original.hash}`;
  const changed = href !== originalHref;
  return { snapshot, href, changed, history: changed ? "replace" : "none" };
}

export function patchRoute(input: string | URL, patch: RoutePatch): { href: string; history: "push" | "replace" } {
  const current = canonicalizeRoute(input).snapshot;
  const params = { ...current.params };
  let history: "push" | "replace" = "replace";
  for (const key of ROUTE_PARAM_ORDER) {
    const value = patch[key];
    if (value === undefined) continue;
    if (value === null || value === "") delete params[key];
    else params[key] = value;
    if (ROUTE_HISTORY_POLICY[key] === "push") history = "push";
  }
  return { href: canonicalizeRoute(formatRoute({ ...current, params })).href, history };
}
