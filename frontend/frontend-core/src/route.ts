// Legacy-only parameters (workbench, runtime_view, runtime_resource, automation_view,
// session, origin, lane, entry, extension, intent, binding, provider_target, lens,
// team_area, team_task, ptab, content_view, promotion, run, team_node, team_view,
// team_item, division, connection_view) stay parseable so that old links can be rewritten.
export const ROUTE_PARAM_ORDER = [
  "v", "project_view", "user_view", "type_key", "entry_id", "harness", "draft", "draft_path", "share", "share_intent", "share_instance", "assistant", "assistant_target", "provider_target", "agent_view", "automation_view", "machine", "agent", "run", "binding", "job", "capability", "workbench", "session", "project", "task", "task_project", "task_scope", "origin", "lane", "entry",
  "kind", "tag", "obj", "dim", "group", "q", "ptab", "content_view", "work_view", "extension", "task_view", "intent", "doc", "promotion", "root", "path", "today_view", "act", "f", "mode", "msg",
  "lens", "team_area", "division", "team_node", "team_view", "team_item", "team_task", "method_ref", "axis", "bucket", "knowledge", "system", "source",
  "desk_path", "health_view", "connection_view", "settings_view", "role_surface", "role_ref", "runtime_view", "runtime_resource", "seed", "sel", "surface",
] as const;

export type RouteParam = (typeof ROUTE_PARAM_ORDER)[number];
export type HistoryPolicy = "push" | "replace" | "client-persist-only";
export type RoutePatch = Partial<Record<RouteParam, string | null>>;

export const ROUTE_HISTORY_POLICY: Readonly<Record<RouteParam, Exclude<HistoryPolicy, "client-persist-only">>> = {
  project_view: "push", user_view: "push", type_key: "push", entry_id: "push", harness: "replace", draft: "push", draft_path: "push", share: "push", share_intent: "replace", share_instance: "replace",
  v: "push", assistant: "replace", assistant_target: "replace", provider_target: "replace", agent_view: "replace", automation_view: "replace", machine: "push", agent: "push", run: "push", binding: "push", job: "push", capability: "push", workbench: "replace", session: "push",
  project: "push", task: "push", task_project: "replace", task_scope: "replace", origin: "replace", lane: "replace", entry: "replace", kind: "replace", tag: "replace", obj: "push",
  dim: "replace", group: "replace", q: "replace", ptab: "replace", content_view: "replace", work_view: "replace", extension: "replace", task_view: "replace", intent: "push", doc: "push", promotion: "push", root: "push", path: "push", today_view: "replace", act: "replace",
  f: "replace", mode: "replace", msg: "push", lens: "replace", team_area: "replace", division: "replace",
  team_node: "replace", team_view: "replace", team_item: "push", team_task: "push", method_ref: "push", axis: "replace", bucket: "replace", knowledge: "replace", system: "replace",
  source: "push", desk_path: "push", health_view: "replace", connection_view: "push", settings_view: "push", role_surface: "replace", role_ref: "push", runtime_view: "replace", runtime_resource: "push",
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
    if (params.automation_view === "schedules") return ["v", "automation_view", "job", "sel", "act"];
    return ["v", "automation_view"];
  }
  if (v === "agent") {
    if (params.agent_view === "connect") return ["v", "agent_view"];
    return ["v", "agent_view", "machine", "agent", "session"];
  }
  if (v === "projects") return params.project_view === "types"
    ? ["v", "project_view", "type_key", "q"]
    : ["v", "tag", "obj", "dim", "group", "q", "path", "doc"];
  // `group` narrows the member wall to one origin (resource-experience spec 7.2); `q` searches the explorer's tree.
  if (v === "team") return params.team_view === "market"
    ? ["v", "team_view", "entry_id", "harness", "q"] : ["v", "q", "obj", "group", "method_ref"];
  if (v === "user") return params.user_view === "sent"
    ? ["v", "user_view", "draft", "draft_path", "share", "share_intent", "share_instance"]
    : !params.user_view || params.user_view === "inbox" ? ["v", "user_view", "share", "share_intent", "share_instance"]
    : ["v", "user_view"];
  if (v === "work") return ["v", "work_view", "project", "q", "task", "sel"];
  if (v === "system") return params.system === "health" ? ["v", "system", "source", "health_view"]
    : params.system === "architecture" ? ["v", "system", "role_surface", "role_ref"]
    : params.system === "files" ? ["v", "system", "path"]
    : params.system === "members" ? ["v", "system"]
    // 主机 › 概览 is the page without a `system` value; `settings_view=address` opens its address form.
    : ["v", "system", "settings_view"];
  // 应用设置: one tab of this application's settings; 连接: no parameters.
  if (v === "settings") return ["v", "settings_view"];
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
    const moved = { runtime: "running", execution: "running", dispatch: "running", automation: "schedules" }[params.agent_view ?? ""];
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
    params.connection_view ??= "members";
  }
  if (params.v === "onboarding" && !params.system && params.connection_view === "programs") {
    // 程序访问 became the 已允许 list of Agent › 接入新 Agent (round two 08-C6).
    params.v = "agent";
    params.agent_view = "connect";
    delete params.connection_view;
  }
  if (params.v === "onboarding" && !params.system && (!params.connection_view || ["machines", "add"].includes(params.connection_view))) {
    params.v = "agent";
    params.agent_view = "connections";
    delete params.connection_view;
  }
  if (params.v === "map" && params.kind === "team") {
    // 能力建设, 治理 and 能力优化 (lens / team_area) were removed in 2026-11; every old
    // Team area link lands on the roster.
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
  onboardingToSystem(params);
  workAutomationToProject(params);
}

/**
 * 工作 › 项目自动化 was removed in round two (07-5): a Project's
 * `resources/automation.md` is edited on the project page, and its dispatch is
 * paused there too. Old links open that Project's resources folder.
 */
function workAutomationToProject(params: Partial<Record<RouteParam, string>>): void {
  if (params.v !== "work" || params.work_view !== "automation") return;
  delete params.work_view;
  const project = params.project ?? "";
  if (!/^[A-Za-z0-9._~-]{1,128}$/.test(project) || project === "none") return;
  params.v = "projects";
  params.obj = `project:${project}`;
  params.path = "resources";
  for (const key of ["project", "q", "task", "sel", "tag", "doc"] as const) delete params[key];
}

/**
 * 系统 lived at `v=onboarding` until round two (08-C7). It is now 主机 at
 * `v=system` (概览 · 文件 · 成员 · 运行状态); every old system address lands on
 * the nearest new place.
 */
function onboardingToSystem(params: Partial<Record<RouteParam, string>>): void {
  if (params.v !== "onboarding") return;
  params.v = "system";
  if (params.system === "infra" || params.system === "integrations") {
    // 信息集成 and 基础设施 were retired; their links land on 诊断 › 健康.
    params.system = "health";
    delete params.axis;
    delete params.bucket;
    delete params.capability;
    delete params.obj;
    delete params.q;
  }
  if (!new Set(["files", "health", "architecture"]).has(params.system ?? "")) {
    // 接入与权限 (members, address, update, the retired external-tools tab and
    // any unknown system page) became 设置.
    params.system = "settings";
    const view = params.connection_view;
    if (view === "address" || view === "update" || view === "members") params.settings_view = view;
  }
  delete params.connection_view;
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
  const acceptedViews = new Set(["home", "agent", "projects", "team", "work", "automation", "system", "user", "settings", "connection"]);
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
    // 知识同步 (agent_view=knowledge) was removed in round one: sessions and their
    // 归档方案 live on each Agent. Its links (and their run / agent_ref filter) land on Agent.
    if (params.agent_view === "knowledge") {
      delete params.agent;
      delete params.run;
    }
    if (!new Set(["connections", "connect"]).has(params.agent_view ?? "connections")) params.agent_view = "connections";
    if ((params.agent_view ?? "connections") === "connections") delete params.agent_view;
    if (params.machine !== undefined && !/^machine:\/\/[a-z0-9][a-z0-9._-]{0,127}$/.test(params.machine)) delete params.machine;
    if (params.session !== undefined && !/^rrun_[a-f0-9]{32}$/.test(params.session)) delete params.session;
    if (params.session && !params.agent) delete params.session;
    if (params.machine) { delete params.agent; delete params.session; }
  }
  if (params.v === "team") {
    // One member list since round one (S6): the Role tree (team_node / team_view /
    // team_item / division), the Team areas 能力建设, 治理 and 能力优化 (team_area /
    // team_task / lens) and the resource and Skill/Tool object pages are gone; their
    // links land on the team. A member opens as `obj=role:<name>`.
    for (const key of ["team_node", "team_item", "division", "team_area", "team_task", "lens"] as const) delete params[key];
    if (params.team_view !== "market") delete params.team_view;
    if (params.obj && !/^role:[^/]{1,128}$/.test(params.obj)) delete params.obj;
  }
  if (params.v === "projects") {
    if (params.project_view !== "types") delete params.project_view;
    if (params.type_key && !/^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$/.test(params.type_key)) delete params.type_key;
    if (params.dim === "category") delete params.dim;
    // One project page since round one (S6): the 概况 / 内容 tabs, the 长期文档 and
    // 沉淀审核 views (now the Review rail) and the Project Intent tab are gone.
    // Old content links keep the folder and page they pointed at.
    if (params.extension === "intent") {
      delete params.doc;
      delete params.path;
    }
    for (const key of ["ptab", "content_view", "promotion", "extension", "intent"] as const) delete params[key];
    if (!params.obj) {
      delete params.doc;
      delete params.path;
    }
  }
  if (params.v === "user") {
    if (!new Set(["inbox", "sent", "account", "bindings"]).has(params.user_view ?? "")) delete params.user_view;
    if (params.user_view === "inbox") delete params.user_view;
    if (params.user_view === "sent" && params.draft) delete params.share;
    else delete params.draft_path;
    if (params.draft_path && (params.draft_path.includes("\\") || params.draft_path.split("/").some((part) => !part || part === "." || part === ".."))) delete params.draft_path;
  }
  if (params.v === "work") {
    if (params.project !== undefined && !/^(none|[A-Za-z0-9._~-]{1,128})$/.test(params.project)) delete params.project;
    if ((params.work_view ?? "board") !== "dag") delete params.work_view;
    if (params.task !== undefined && !/^[0-9]+$/.test(params.task)) delete params.task;
    if (params.sel !== undefined && !/^[0-9]+$/.test(params.sel)) delete params.sel;
    if (params.work_view !== "dag") delete params.sel;
  }
  if (params.v === "system" && params.system === "settings") {
    // 主机 has no 设置 layer any more: 成员 is its own page, 访问地址 and 版本更新
    // are rows of 概览, and 外观 belongs to this application's settings.
    const view = params.settings_view;
    if (view === "appearance") {
      params.v = "settings";
      delete params.system;
    } else if (view === "members") {
      params.system = "members";
      delete params.settings_view;
    } else {
      delete params.system;
      if (view !== "address") delete params.settings_view;
    }
  }
  if (params.v === "settings") {
    // 应用设置: 通用 · 外观 · 关于与更新 · 诊断. Without a tab the page opens the first one this platform has.
    if (!new Set(["general", "appearance", "updates", "diagnostics"]).has(params.settings_view ?? "")) delete params.settings_view;
  }
  if (params.v === "system") {
    // 主机 is 概览 · 文件 · 成员 · 运行状态 (健康, 架构); 概览 is its first page and has no `system` value.
    if (!new Set(["files", "members", "health", "architecture"]).has(params.system ?? "")) delete params.system;
    if (!params.system && params.settings_view !== "address") delete params.settings_view;
    if (params.system === "health") {
      if (!new Set(["sources", "storage"]).has(params.health_view ?? "sources")) params.health_view = "sources";
      if ((params.health_view ?? "sources") === "sources") delete params.health_view;
    }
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
