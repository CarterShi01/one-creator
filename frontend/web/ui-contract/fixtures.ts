import { sealTeamTree } from "../../contract/fixtures/managed-team-tree.mjs";
import type { Page, Route } from "@playwright/test";
import { readFileSync } from "node:fs";

/** The server's action catalog (`GET /v1/actions?kind=all`), dumped from oc_app/capabilities/action_catalog.py. */
const actionCatalog = JSON.parse(readFileSync(new URL("./action-catalog.fixture.json", import.meta.url), "utf8")) as {
  readonly actions: ReadonlyArray<{ readonly kind: string }>;
};

const quietModules = Object.fromEntries(["project", "work", "team", "system", "automation"].map((name) => [name, { waiting: 0, unseen: 0 }]));

/** Nothing waits for the person and no Agent changed anything: no dots, a quiet bell. */
export const quietAttentionFixture = {
  ok: true, schema: "oc.attention/1", items: [], waiting: 0, modules: quietModules, observed_at: "2026-09-01T21:00:00+08:00",
};

/**
 * The current setup contract (`oc.agent-setup/3`) as `distribution/bundle/setup.py`
 * serves it on `/api/setup` and `/v1/distribution/setup`: the exact lines per
 * known Agent and the one sentence every OC page shows.
 */
export function setupContractV3(origin: string) {
  const endpoint = `${origin}/mcp`;
  return {
    schema_version: "oc.agent-setup/4", product: "ContextOctopus", oc_origin: origin,
    setup_url: `${origin}/setup`, contract_url: `${origin}/api/setup`,
    connect: { schema: "oc.agent-connect/1", preferred: "direct_mcp",
      summary: "Connecting an Agent is one MCP endpoint and one browser consent.",
      steps: [`Add ${endpoint} to this Agent as a streamable-http MCP server named oc.`, "Start the Agent's MCP sign-in; the person picks its kind and role on the consent page."],
      not_needed: ["OC Client", "a local OC", "a bearer token"] },
    direct_mcp: { schema: "oc.direct-mcp-setup/1", preferred: true, endpoint, transport: "streamable-http",
      authorization: "oauth-authorization-code-pkce", browser_confirmation: true,
      clients: [
        { id: "claude", label: "Claude Code", connection_name: "oc", add_command: `claude mcp add --transport http oc ${endpoint}`,
          login_command: "",
          lines: [`claude mcp add --transport http oc ${endpoint}`], then: "然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。" },
        { id: "codex", label: "Codex", connection_name: "oc", add_command: `codex mcp add oc --url ${endpoint}`,
          login_command: "codex mcp login oc",
          lines: [`codex mcp add oc --url ${endpoint}`, "codex mcp login oc"], then: "第二行会打开浏览器，在里面同意一次。" },
        { id: "hermes", label: "Hermes", connection_name: "oc", add_command: "", login_command: "", lines: [],
          then: `在 Hermes 的配置里加入 oc：url 为 ${endpoint}，然后运行 hermes mcp login oc。` },
      ],
      instruction: `请把你自己接入我的 OC：把 ${endpoint} 添加为名为 oc 的 MCP 服务（streamable-http），然后发起它的 MCP 登录，我会在浏览器里同意一次，并在同意页选好你是哪个 Agent。不要向我要密码或 token；做不到的步骤如实告诉我。完整说明在 ${origin}/setup 。`,
      generic: "Add the endpoint as a streamable-http MCP server named oc and start the Agent's own MCP sign-in.",
    },
    dispatch: { schema: "oc.agent-dispatch/2", role: "work/claim",
      tools: { register: "work/claim/register-agent", next: "work/claim/next-task", report: "work/claim/report-progress",
        ask: "work/claim/ask-human", submit: "work/claim/submit-task", release: "work/claim/release-task" },
      when: "Only when your person tells you to take work from OC.",
      instruction: "Open OC through its connector, enter work/claim and call next-task with your agent id." },
    directory: [
      { id: "claude", name: "Claude Code", verified: false, roles: ["hosting"],
        connect: { lines: [`claude mcp add --transport http oc ${endpoint}`], then: "然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。" },
        hosting: { install_hint: "npm install -g @anthropic-ai/claude-code", login_hint: "claude /login" }, resident: null },
      { id: "codex", name: "Codex", verified: false, roles: ["hosting"],
        connect: { lines: [`codex mcp add oc --url ${endpoint}`, "codex mcp login oc"], then: "第二行会打开浏览器，在里面同意一次。" },
        hosting: { install_hint: "npm install -g @openai/codex", login_hint: "codex login" }, resident: null },
    ],
    agents: [{ name: "claude", label: "Claude Code", mcp: "supported" }, { name: "codex", label: "Codex", mcp: "supported" }],
    consent: { mcp: { required: true, scope: "当前机器和当前 Agent 的 MCP 访问" } },
    limitations: ["原生 IDE 自动 Session 捕获不支持。"],
  };
}

/** `GET /v1/usage` rows: a project opened today and used this week. */
export const usageFixture = [
  { subject: "project://algorithm_practice", last_read_at: new Date().toISOString(), last_write_at: null, last_actor: "human",
    counts: { "1d": { read: 1, write: 0 }, "3d": { read: 3, write: 0 }, "7d": { read: 5, write: 0 }, "30d": { read: 9, write: 1 } }, score: 4.2 },
];

export async function mockProbeApi(page: Page) {
  await page.route("**/v1/changes", (route) => route.fulfill({ status: 503, json: { detail: "UI fixture uses degraded realtime" } }));
  await page.route("**/v1/attention", (route) => route.fulfill({ json: quietAttentionFixture }));
  // The usage ledger (Contexture ADR 026): what was opened and written lately; opening an object reports a view.
  await page.route((url) => url.pathname === "/v1/usage", (route) => {
    const prefix = new URL(route.request().url()).searchParams.get("prefix") ?? "";
    return route.fulfill({ json: { schema: "oc.usage/1", enabled: true, prefix,
      subjects: usageFixture.filter((row) => row.subject.startsWith(prefix)) } });
  });
  await page.route((url) => url.pathname === "/v1/usage/views", (route) => route.fulfill({ status: 202, json: { ok: true } }));
  // The ribbon reads the whole catalog (`kind=all`); older callers get the Agent actions only.
  await page.route((url) => url.pathname === "/v1/actions", (route) => {
    const url = new URL(route.request().url());
    const kind = url.searchParams.get("kind") ?? "agent";
    const actions = actionCatalog.actions.filter((action) => kind === "all" || action.kind === kind);
    return route.fulfill({ json: { actions, count: actions.length } });
  });
  await page.route((url) => url.pathname === "/v1/space/history", (route) => route.fulfill({ json: { entries: [], next_cursor: null } }));
  await page.route("**/v1/automation/seen", (route) => route.fulfill({ json: { ok: true, changed: false, marked: 0 } }));
  await page.route("**/v1/server-info", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({
      schema: "oc.server-info/1", product_version: "ui-contract", api_contract: 1,
      official_origin: "https://contextoctopus.example", public_origin: null,
    }),
  }));
  // The signed-in pages read the setup contract through /v1 (round two, 06-F7).
  await page.route("**/v1/distribution/setup", (route) => route.fulfill({ json: setupContractV3(new URL(route.request().url()).origin) }));
  await page.route("**/health/live", (route) => route.fulfill({
    contentType: "application/json",
    body: JSON.stringify({ ok: true, facade: "OC App test facade" }),
  }));
  await page.route("**/v1/me", (route) => route.fulfill({
    contentType: "application/json",
    headers: { "set-cookie": `oc_cache_scope=${"e".repeat(64)}; Path=/; SameSite=Lax` },
    body: JSON.stringify({
      login_required: true,
      authed: true,
      user: "founder",
      principal: {
        kind: "founder",
        id: "e2e",
        identity: { email: "builder@example.com", display_name: "Private Builder" },
        permissions: ["automation.manage", "team.govern", "information.manage", "architecture.use", "runtime.infrastructure"],
      },
    }),
  }));
}

export const m5ProjectFixture = {
  slug: "algorithm_practice", title: "algorithm_practice", status: "active", parent: "learning",
  types: ["goal"], tags: ["knowledge"], description: "建立可复盘的算法训练闭环。", exposure: "private",
  running: 1, blocked: 1, ready: 2,
  attention: { severity: "high", note: "DP 状态定义仍是当前训练瓶颈" },
  instances: [{ kind: "card", name: "Task #305", state: "blocked", detail: "DP 状态定义复盘" }],
};

export const m5ParentProjectFixture = {
  slug: "learning", title: "学习", status: "active", types: ["area"], tags: [],
  description: "持续建立可迁移能力。", exposure: "private",
  running: 0, blocked: 0, ready: 0, instances: [],
};

export const m5SpacePageFixture = {
  observed_at: "2026-09-01T20:10:00+08:00",
  projects: [{ key: "root", label: "项目", projects: [m5ParentProjectFixture, m5ProjectFixture] }],
  team: {
    roles: 4,
    divisions: [{ key: "project", label: "项目类型", count: 2 }, { key: "product", label: "产品", count: 1 }, { key: "engineering", label: "工程", count: 1 }],
    portal: {
      stats: { roles: 4, resources: 5, by_kind: [{ kind: "skill", count: 4 }, { kind: "mcp", count: 1 }], marketplaces: 1, pending_drafts: 1 },
      roster: [
        { name: "area", division: "project", hand: "mcp", is_orchestrator: false, does: "约束长期责任域项目。", resources: [{ kind: "skill", names: ["manage-area-project"] }], resource_count: 1 },
        { name: "architect", division: "product", hand: "codex", is_orchestrator: true, does: "约束系统边界并审阅演进证据。", resources: [{ kind: "skill", names: ["architecture-review", "source-grounding"] }, { kind: "mcp", names: ["brain-mcp"] }], resource_count: 3 },
        { name: "goal", division: "project", hand: "mcp", is_orchestrator: false, does: "约束有限结果项目。", resources: [{ kind: "skill", names: ["manage-goal-project"] }], resource_count: 1 },
        { name: "operator", division: "engineering", hand: "claude-code", is_orchestrator: false, does: "维护运行链路与恢复路径。", resources: [{ kind: "skill", names: ["source-grounding"] }, { kind: "mcp", names: ["brain-mcp"] }], resource_count: 2 },
      ],
      resources: [
        { name: "architecture-review", kind: "skill", does: "核对声明边界", source: "one-creator", division: "product", consumers: ["architect"], inherited: [], orphan: false },
        { name: "manage-area-project", kind: "skill", does: "约束长期责任域项目", source: "one-creator", division: "project", consumers: ["area"], inherited: [], orphan: false },
        { name: "manage-goal-project", kind: "skill", does: "约束有限结果项目", source: "one-creator", division: "project", consumers: ["goal"], inherited: [], orphan: false },
        { name: "source-grounding", kind: "skill", does: "绑定事实来源", source: "one-creator", division: "product", consumers: ["architect", "operator"], inherited: ["team"], orphan: false },
        { name: "brain-mcp", kind: "mcp", does: "读取私域事实", source: "core", division: "engineering", consumers: ["architect", "operator"], inherited: [], orphan: false },
      ],
      drafts: [{ draft_id: "draft-m8", kind: "team_resource", status: "candidate", source: "evolution-run", created_at: "2026-09-04T13:00:00+08:00", created_by: "founder", title: "收紧 source-grounding 边界", reason: "跨来源读取缺少拒绝态证据。", effect: "加入 fail-closed 评测。", targets: [{ object_ref: "team-resource:source-grounding" }] }],
      health: [{ kind: "orphan", name: "unused-tool", detail: "声明存在但没有 Role 消费。", severity: "high" }, { kind: "thin_role", name: "operator", detail: "只有两项能力绑定。", severity: "info" }],
    },
  },
  infra: [
    { category: "机器", items: [{ name: "core-host", ref: "infra://machine/core-host", title: "Core Host", description: "私域 Authority 与数据承重节点。", layer: "host", platform: "linux", status: "active", declared_in: "substrate/machines/core.yaml", recover_how: "按 core recovery runbook 重建。", presence: true, health: "ok", critical: true, freshness: "20s", expectations: [{ name: "docker-ready", severity: "critical", state: "ok", detail: "daemon reachable", source: "declared" }], impacted_capabilities: ["account", "assistant", "team"] }] },
    { category: "机制", items: [{ name: "assistant-stream", ref: "infra://mechanism/assistant-stream", title: "Assistant Stream", description: "外部 Provider 事件通道。", domain: "路由调用", layer: "compose", status: "active", declared_in: "ops/compose/stack.yml", recover_how: "核对外部 Provider 与 Panel 的观测连接", presence: true, health: "red", critical: true, freshness: "unknown", expectations: [{ name: "sse-ready", severity: "critical", state: "red", detail: "last probe timed out", source: "declared" }], impacted_capabilities: ["assistant.chat", "assistant.events"] }, { name: "unwatched-worker", ref: "infra://mechanism/unwatched-worker", title: "Unwatched Worker", description: "后台清理任务。", domain: "调度编排", layer: "in-container", status: "active", declared_in: "ops/startup-catalog.yaml", presence: true, health: "unknown", critical: false, expectations: [], impacted_capabilities: ["retention"] }] },
    { category: "手", items: [{ name: "beijing-hand", ref: "infra://hand/beijing-hand", title: "Beijing Hand", description: "公网发布席位。", layer: "remote-node", engine: "codex", machine_ref: "infra://machine/beijing", status: "active", declared_in: "account admission", presence: true, health: "skip", critical: false, expectations: [], impacted_capabilities: ["deploy"] }] },
    { category: "账号", items: [{ name: "archive-account", ref: "infra://account/archive", title: "Archive Account", description: "离线归档额度。", layer: "data-store", status: "planned", declared_in: "storage/catalog", presence: false, health: "unknown", critical: true, expectations: [], impacted_capabilities: ["archive"] }] },
  ],
  infra_findings: ["assistant-stream: last probe timed out", "archive-account: declared but absent"],
  sources: { projects: { ok: true, state: "ok", fetched_at: "2026-09-01T20:10:00+08:00" }, team: { ok: true, state: "ok" }, infra: { ok: true, state: "ok" } },
};

type SpaceFixture = typeof m5SpacePageFixture;
type Row = Record<string, unknown>;

const INFRA_CATEGORY_KEY: Record<string, string> = { 机器: "machine", 手: "hand", 硬件: "hardware", 机制: "mechanism", 账号: "account" };
const INFRA_DOMAIN_KEY: Record<string, string> = {
  "调度·编排": "scheduling", "Resource·存储": "knowledge-storage", "接入·IO": "io-access", "路由·调用": "routing", 运行时基底: "runtime-substrate",
};

/**
 * The raw OC App `/v1` authority answers that the browser views layer composes
 * into a Space page. Derived from a composed Space fixture so specs can keep
 * describing pages while the network carries only authority shapes.
 */
export function spaceAuthorityFixture(space: SpaceFixture = m5SpacePageFixture) {
  const cards = space.projects.flatMap((group) => group.projects) as Row[];
  const projects = cards.map(({ running: _running, blocked: _blocked, ready: _ready, attention: _attention, ...rest }) => rest);
  const portal = space.team.portal as unknown as Row & { roster: Row[]; resources: Row[]; drafts?: Row[] };
  const names = (role: Row, kind: string) => ((role.resources as { kind: string; names: string[] }[] | undefined) ?? [])
    .find((group) => group.kind === kind)?.names ?? [];
  const roles = portal.roster.map((role) => ({
    name: role.name, division: role.division, hand: role.hand, is_orchestrator: role.is_orchestrator === true,
    description: role.does, ...(role.project ? { project: role.project } : {}), ...(role.graph_version ? { graph_version: role.graph_version } : {}),
    skills: names(role, "skill"), mcp: names(role, "mcp"), plugins: names(role, "cc-plugin"),
  }));
  const resources = portal.resources.map(({ consumers: _consumers, inherited: _inherited, orphan: _orphan, division, ...rest }) => ({
    ...rest, ...(typeof division === "string" ? { labels: { division } } : {}),
  }));
  const buckets: Record<string, Row[]> = {};
  for (const group of space.infra as { category: string; items: Row[] }[]) {
    const key = INFRA_CATEGORY_KEY[group.category];
    if (!key) continue;
    buckets[key] = [...(buckets[key] ?? []), ...group.items.map(({ freshness: _freshness, domain, ...atom }) => ({
      ...atom, ...(typeof domain === "string" ? { domain: INFRA_DOMAIN_KEY[domain] ?? domain } : {}),
    }))];
  }
  return {
    projects: { projects },
    // Every listed member says where it came from (round two, `origin`); 「培养中」: a pending draft would add this member.
    roster: { count: roles.length, roles: roles.map((role) => ({ ...role, title: role.name, origin: "builtin" })),
      groups: { 内置: roles.length, 我沉淀的: 0, 培养中: 1 }, candidates: [M8_CANDIDATE] },
    resources: { resources },
    drafts: { drafts: portal.drafts ?? [] },
    catalog: { buckets, findings: space.infra_findings, health_available: true },
  };
}

/** A pending add_profile draft: its member is listed as 培养中. */
const M8_CANDIDATE = {
  name: "release-check", description: "发版前逐项核对签名、安装与回滚。", hand: "claude-code", project: "one-creator",
  group: "培养中", status: "candidate", draft_id: "draft-m8", title: "招新：发布检查", created_at: "2026-09-04T13:00:00+08:00",
};

/**
 * `GET /v1/team/roster` as the server projects it from an accepted Team tree
 * (graph_team.TeamGraphProjection): one row per profile, titled by its node
 * name, `captured` when an approved draft minted it (`oc.rt.profile.*`).
 */
export function teamRosterFromTree(tree: { catalog: { nodes: ReadonlyArray<{ ref: string; name: string; kind: string }> };
  identities: ReadonlyArray<{ ref: string; node_id: string; profile_id?: string }>; roster: ReadonlyArray<Record<string, unknown>> },
  candidates: ReadonlyArray<Record<string, unknown>> = []) {
  const roles = tree.roster.map((row) => {
    const version = row.graph_version as { node_id?: string } | undefined;
    const identity = tree.identities.find((item) => item.node_id === version?.node_id || item.profile_id === row.name);
    const node = tree.catalog.nodes.find((item) => item.ref === identity?.ref);
    const origin = String(identity?.node_id ?? "").startsWith("oc.rt.profile.") ? "captured" : "builtin";
    return { ...row, title: node?.name ?? String(row.name), origin };
  });
  const count = (origin: string) => roles.filter((row) => row.origin === origin).length;
  return { count: roles.length, roles, groups: { 内置: count("builtin"), 我沉淀的: count("captured"), 培养中: candidates.length }, candidates };
}

/** Serve the `/v1` reads behind Space pages (`/v1/projects`, Team, Operations catalog). */
export async function mockSpaceAuthorities(page: Page, space: SpaceFixture = m5SpacePageFixture) {
  const raw = spaceAuthorityFixture(space);
  const json = (body: unknown) => ({ contentType: "application/json", body: JSON.stringify(body) });
  const get = (body: () => unknown) => (route: Route) => route.request().method() === "GET" ? route.fulfill(json(body())) : route.fallback();
  await page.route("**/v1/projects", get(() => raw.projects));
  await page.route("**/v1/team/roster", get(() => raw.roster));
  await page.route("**/v1/team/resources", get(() => raw.resources));
  await page.route("**/v1/team/drafts", get(() => raw.drafts));
}

export async function mockM5Api(page: Page) {
  await mockSpaceAuthorities(page);
  await page.route("**/v1/work/board?*", (route) => {
    const url = new URL(route.request().url());
    const status = url.searchParams.get("status") ?? "todo";
    const project = url.searchParams.get("project");
    const query = (url.searchParams.get("query") ?? url.searchParams.get("q") ?? "").toLowerCase();
    const task = { id: "305", ref: "work://task/305", project: "algorithm_practice", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "work://task/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" };
    const tasks = status === task.status && (!project || project === task.project)
      && (!query || `${task.title} ${task.project} ${task.assignee}`.toLowerCase().includes(query)) ? [task] : [];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      schema_version: "oc.task-board-column/2", level: "root", status, project, query, count: tasks.length,
      total: tasks.length, tasks, next_cursor: null,
    }) });
  });
  await page.route("**/v1/work/dag?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.task-dag/2", project: "algorithm_practice", root_id: "305", selected_id: "305",
    cards: [{ id: "303", ref: "work://task/303", project: "algorithm_practice", title: "整理三道题的耗时记录",
      description: "汇总状态定义、转移、实现和调试耗时。", status: "done", assignee: "researcher", dependencies: [], dag: { root_id: "305", root_ids: ["305"], role: "task", size: 3 },
      execution: { mode: "automatic", hand: "claude-code", materials_committed: true }, revision: "rev-303" },
      { id: "304", ref: "work://task/304", project: "algorithm_practice", title: "比较状态定义瓶颈",
      description: "比较记录并形成可复用判断。", status: "running", assignee: "researcher", dependencies: ["303"], dag: { root_id: "305", root_ids: ["305"], role: "task", size: 3 },
      execution: { mode: "automatic", hand: "claude-code", materials_committed: true }, revision: "rev-304" },
      { id: "305", ref: "work://task/305", project: "algorithm_practice", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "work://task/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" }], links: [{ parent: "303", child: "304" }, { parent: "304", child: "305" }], truncated: false,
  }) }));
  await page.route("**/v1/project-resources/list?*", (route) => {
    const path = new URL(route.request().url()).searchParams.get("path") ?? "";
    const entries = path === "resources" ? [{
      ref: "project://algorithm_practice/context/resources/memory.md", name: "memory.md",
      kind: "file", bytes: 54, etag: "resource-memory",
    }] : [{
      ref: "project://algorithm_practice/context/resources", name: "resources", kind: "directory",
    }, {
      ref: "project://algorithm_practice/context/notes", name: "notes", kind: "directory",
    }, ...["product", "design", "adr", "research", "runbook", "reference"].map((name) => ({
      ref: `project://algorithm_practice/context/${name}`, name, kind: "collection" as const,
      location: "project-resource" as const, enabled: true,
    }))];
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({
      ref: `project://algorithm_practice/context${path ? `/${path}` : ""}`,
      kind: "listing", entries,
    }) });
  });
  await page.route("**/v1/project-resources/read?*", (route) => new URL(route.request().url()).searchParams.get("subject_ref") !== "project://algorithm_practice" ? route.fallback() : route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ref: "project://algorithm_practice/context/resources/memory.md", kind: "file",
    content: "# 训练判断\n\n三次卡顿都发生在状态定义阶段。", encoding: "utf-8",
    bytes: 54, etag: "resource-memory", truncated: false,
  }) }));
  await page.route("**/v1/work/tasks?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    observed_at: "2026-09-01T20:11:00+08:00", project: "algorithm_practice",
    tasks: [{ id: "305", ref: "work://task/305", project: "algorithm_practice", title: "DP 状态定义复盘",
      description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"], context_ref: "work://task/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
      execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305" }],
  }) }));
  await page.route("**/v1/work/task?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    id: "305", ref: "work://task/305", project: "algorithm_practice", title: "DP 状态定义复盘",
    description: "对最近三道题记录四段耗时。", status: "blocked", assignee: "researcher", dependencies: ["304"],
    context_ref: "work://task/305/context", dag: { root_id: "305", root_ids: ["305"], role: "root", size: 3 },
    execution: { mode: "manual", hand: "claude-code" }, revision: "rev-305",
  }) }));
  await mockLeaseApi(page);
  // 补充说明: the Task's notes, appended by the page and read back for its 进展 timeline.
  const notes: { comment_id: string; author: string; body: string; created_at: string }[] = [];
  await page.route((url) => url.pathname === "/v1/work/comments", (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { body: string };
      notes.push({ comment_id: `c-${notes.length + 1}`, author: "你", body: body.body, created_at: "2026-09-04T14:02:00+08:00" });
      return route.fulfill({ status: 201, json: { ok: true, comment_id: `c-${notes.length}` } });
    }
    return route.fulfill({ json: { project: "algorithm_practice", task_id: "305", count: notes.length, comments: notes } });
  });
  await page.route("**/v1/work/context?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema_version: "oc.task-context-view/2", task_ref: "work://task/305",
    root_task_id: "305", scope: "task", trust: "working", context_ref: "work://task/305/context",
    documents: [
      { name: "spec.md", edge: "spec", audience: "human", managed: true, present: true,
        ref: "work://task/305/context/spec.md", content: "目标：完成 DP 状态定义复盘。", bytes: 42, etag: "spec-305", truncated: false },
      { name: "brief.md", edge: "contract", audience: "agent", managed: true, present: true,
        ref: "work://task/305/context/brief.md", content: "比较三道题的四段耗时。", bytes: 36, etag: "brief-305", truncated: false },
      { name: "inherited.md", edge: "inherited", audience: "agent", managed: true, present: true,
        ref: "work://task/305/context/inherited.md", content: "上游 #304：状态定义是主要瓶颈。", bytes: 48, etag: "inherited-305", truncated: false },
      { name: "notes.md", edge: "notes", audience: "agent", managed: false, present: false,
        ref: "work://task/305/context/notes.md", content: "", bytes: 0, etag: null, truncated: false },
      { name: "findings.md", edge: "findings", audience: "human+downstream", managed: false, present: false,
        ref: "work://task/305/context/findings.md", content: "", bytes: 0, etag: null, truncated: false },
      { name: "acceptance.md", edge: "acceptance", audience: "human+downstream", managed: false, present: false,
        ref: "work://task/305/context/acceptance.md", content: "", bytes: 0, etag: null, truncated: false },
    ],
  }) }));
}

const m8RoleMapFixtureSource = {
  content_digest: "m8-role-map-digest",
  surfaces: [
    { id: "runtime", label: "运行面", server_ref: "resident://external-fixture", endpoint: "/mcp", execution: "runtime", gateway_tools: ["oc.invoke"], prompts: ["/team"], counts: { role: 3, skill: 3, tool: 2 }, roots: [{ ref: "team", name: "Team", description: "组织能力运行根。", instructions: "所有写入经 Authority。", uses: [], sources: [{ key: "team", owner: "one-creator", classification: "runtime", source: "oc_app/capabilities/team" }], roles: [{ ref: "team/architect", name: "architect", description: "约束系统边界。", instructions: "只基于声明事实。", uses: ["system"], sources: [{ key: "team", owner: "one-creator", classification: "role", source: "profiles/architect.yaml" }], roles: [], skills: [{ ref: "team/architect/skills/architecture-review", name: "architecture-review", kind: "skill", description: "审阅架构证据。", instructions: "# 架构审阅\n\n## 流程\n\n1. 读取证据。\n2. 核对边界。", uses: [] }, { ref: "team/architect/skills/source-grounding", name: "source-grounding", kind: "skill", description: "绑定来源。", instructions: "# 来源绑定\n\n## 执行流程\n\n1. 找到一手来源。\n2. 把结论绑定到证据。", uses: [] }], tools: [{ ref: "team/architect/tools/records", name: "records.read", kind: "tool", description: "读取回执。", uses: [], read_only: true, input_schema: { type: "object", properties: { receipt_id: { type: "string", description: "要读取的回执 id。" }, include_evidence: { type: "boolean", default: false } }, required: ["receipt_id"] } }] }, { ref: "team/operator", name: "operator", description: "维护运行链路。", instructions: "遵循恢复声明。", uses: [], sources: [{ key: "team", owner: "one-creator", classification: "role", source: "profiles/operator.yaml" }], roles: [], skills: [{ ref: "team/operator/skills/source-grounding", name: "source-grounding", kind: "skill", description: "绑定来源。", instructions: "# 来源绑定\n\n## 执行流程\n\n1. 找到一手来源。\n2. 把结论绑定到证据。", uses: [] }], tools: [{ ref: "team/operator/tools/health", name: "health.read", kind: "tool", description: "读取健康。", uses: [], read_only: true, input_schema: { type: "object", properties: {} } }] }], skills: [], tools: [] }] },
    { id: "architecture", label: "架构面", server_ref: "architecture://oc", endpoint: "/architecture/mcp", execution: "disclosure-only", gateway_tools: ["architecture.describe"], prompts: ["/architecture"], counts: { role: 2, skill: 1, tool: 1 }, roots: [{ ref: "system", name: "System", description: "产品系统结构根。", instructions: "只披露，不执行。", uses: [], sources: [{ key: "architecture", owner: "one-creator-system", classification: "declared", source: "oc_app/modules/system" }], roles: [{ ref: "system/account", name: "Account Authority", description: "拥有身份与会话真相。", instructions: "密码只存 scrypt hash。", uses: [], sources: [{ key: "account", owner: "account", classification: "authority", source: "oc_app/modules/account" }], roles: [], skills: [{ ref: "system/account/skills/session", name: "session-policy", kind: "skill", description: "会话纪元策略。", instructions: "# 会话策略\n\n1. 先核对账户状态。\n2. 再核对会话纪元。", uses: [] }], tools: [{ ref: "system/account/tools/epoch", name: "session-epoch", kind: "tool", description: "读取会话纪元。", uses: [], read_only: true }] }], skills: [], tools: [] }] },
  ],
};

interface LegacyFixtureSource { key: string; owner: string; classification: string; source: string }
interface LegacyFixtureMember { ref: string; name: string; kind: "skill" | "tool"; description: string; instructions?: string; uses: string[]; read_only?: boolean; input_schema?: Record<string, unknown>; sources?: LegacyFixtureSource[] }
interface LegacyFixtureRole { ref: string; name: string; description: string; instructions: string; uses: string[]; sources: LegacyFixtureSource[]; roles: LegacyFixtureRole[]; skills: LegacyFixtureMember[]; tools: LegacyFixtureMember[] }

function fixtureExtensions(sources: readonly LegacyFixtureSource[] = []) {
  return sources.length ? { "one-creator/source": { items: sources } } : {};
}

function fixtureCatalog(surface: typeof m8RoleMapFixtureSource.surfaces[number]) {
  const nodes: Record<string, unknown>[] = [];
  const visit = (role: LegacyFixtureRole, parent: string | null, ordinal: number): void => {
    const members = [
      ...role.roles.map((node) => ({ ref: node.ref, kind: "role", slot: "child" })),
      ...role.skills.map((node) => ({ ref: node.ref, kind: "skill", slot: "skill" })),
      ...role.tools.map((node) => ({ ref: node.ref, kind: "tool", slot: "tool" })),
    ];
    nodes.push({ ref: role.ref, kind: "role", name: role.name, description: role.description, presentation: null, plane: "model", parent_ref: parent, ordinal, members, uses: role.uses, dependents: [], role: { authored_instructions: role.instructions, effective_instructions: role.instructions, pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: fixtureExtensions(role.sources) });
    role.roles.forEach((child, index) => visit(child, role.ref, index));
    role.skills.forEach((member, index) => nodes.push({ ref: member.ref, kind: "skill", name: member.name, description: member.description, presentation: null, plane: "model", parent_ref: role.ref, ordinal: role.roles.length + index, members: [], uses: member.uses, dependents: [], role: null, skill: { authored_instructions: member.instructions ?? "", effective_instructions: member.instructions ?? "" }, tool: null, extensions: fixtureExtensions(member.sources) }));
    role.tools.forEach((member, index) => nodes.push({ ref: member.ref, kind: "tool", name: member.name, description: member.description, presentation: null, plane: "model", parent_ref: role.ref, ordinal: role.roles.length + role.skills.length + index, members: [], uses: member.uses, dependents: [], role: null, skill: null, tool: surface.execution === "runtime" ? { execution_available: true, read_only: member.read_only ?? false, input_schema: member.input_schema ?? { type: "object", properties: {} } } : { execution_available: false }, extensions: fixtureExtensions(member.sources) }));
  };
  (surface.roots as unknown as LegacyFixtureRole[]).forEach((role, index) => visit(role, null, index));
  return { schema: "contexture.node-catalog/v1" as const, content_digest: `catalog-${surface.id}`, application: { name: `fixture-${surface.id}`, mode: surface.execution, view: "model" as const, detail: "definition" as const, locale: null, execution_bound: surface.execution === "runtime" }, roots: (surface.roots as unknown as LegacyFixtureRole[]).map((role) => role.ref), counts: surface.counts, nodes };
}

export const m8RoleMapFixture = {
  schema: "oc.mcp-role-map/2" as const,
  content_digest: "m8-role-map-digest",
  surfaces: m8RoleMapFixtureSource.surfaces.map(({ counts: _counts, roots: _roots, ...surface }) => ({ ...surface, catalog: fixtureCatalog({ ...surface, counts: _counts, roots: _roots }) })),
};

type CatalogNode = { ref: string; name: string; kind: "role" | "skill" | "tool"; description: string; parent_ref: string | null; ordinal: number; members: { ref: string; kind: "role" | "skill" | "tool"; slot: string }[]; uses: string[]; dependents: string[] };

/** Managed Team snapshot (the only Team wire) derived from the M8 Role Map Team subtree. */
export function managedM8TeamTree(source: { surfaces: { id: string; catalog: { nodes: unknown[] } }[] } = m8RoleMapFixture,
  actorId = "e2e") {
  const graph = "oc.runtime.ui-fixture";
  const generation = "00000000-0000-4000-8000-0000000000e2";
  const encode = (value: string) => Buffer.from(value).toString("base64url");
  const ref = (id: string) => `ctxg:v1:${encode(graph)}:${generation}:${encode(id)}`;
  const runtime = source.surfaces.find((surface) => surface.id === "runtime")!.catalog.nodes as CatalogNode[];
  const inTeam = (path: string) => path === "team" || path.startsWith("team/");
  const team = runtime.filter((node) => inTeam(node.ref));
  const nodes = team.map((node) => ({
    ref: ref(node.ref), name: node.name, kind: node.kind, description: node.description, presentation: null,
    plane: "model", parent_ref: node.parent_ref === null ? null : ref(node.parent_ref), ordinal: node.parent_ref === null ? 0 : node.ordinal,
    members: node.members.filter((member) => inTeam(member.ref)).map((member) => ({ ref: ref(member.ref), kind: member.kind, slot: member.slot })),
    uses: node.uses.filter(inTeam).map(ref), dependents: node.dependents.filter(inTeam).map(ref),
    role: null, skill: null, tool: null, extensions: {},
  }));
  const counts = { role: 0, skill: 0, tool: 0 };
  team.forEach((node) => { counts[node.kind] += 1; });
  const profiles = team.filter((node) => node.parent_ref === "team" && node.kind === "role");
  const hands: Record<string, [string, string]> = { architect: ["engineering", "claude-code"], operator: ["operations", "claude-code"] };
  return sealTeamTree({
    schema: "oc.team-tree/2", source: "accepted-graph", readiness: "read-only-metadata",
    observed_at: "2026-11-08T00:00:00+00:00",
    view: { actor_id: actorId, tenant_id: "personal", authority_revision: "1", graph_id: graph, revision: "1", generation_uuid: generation },
    root_ref: ref("team"),
    identities: team.map((node) => ({ ref: ref(node.ref), node_id: node.ref,
      ...(profiles.includes(node) ? { profile_id: node.name } : {}) })),
    catalog: {
      schema: "contexture.node-catalog/v1",
      application: { name: "Team", mode: "disclosure-only", view: "model", detail: "summary", locale: null, execution_bound: false },
      roots: [ref("team")], counts, nodes,
    },
    roster: profiles.map((node) => ({
      name: node.name, division: hands[node.name]?.[0] ?? "", hand: hands[node.name]?.[1] ?? "claude-code",
      description: node.description, assignable: false,
      is_orchestrator: node.members.some((member) => member.kind === "skill" && team.find((item) => item.ref === member.ref)?.name === "kanban-orchestrator"),
      graph_version: { graph_id: graph, node_id: node.ref, revision: "1", generation_uuid: generation,
        skill_node_ids: node.members.filter((member) => member.kind === "skill").map((member) => member.ref), reference: ref(node.ref) },
    })),
  });
}

export const m8TeamTreeFixture = managedM8TeamTree();

export async function mockM8OperationsApi(page: Page) {
  // A member's versions: two revisions changed it; the graph history carries why.
  await page.route((url) => url.pathname === "/v1/graph/node-history", (route) => route.fulfill({ json: {
    graph_id: "oc.runtime", node_id: new URL(route.request().url()).searchParams.get("node_id"), revisions: ["1", "3"] } }));
  await page.route((url) => url.pathname === "/v1/graph/history", (route) => route.fulfill({ json: {
    graph_id: "oc.runtime", head: "3", revisions: [
      { revision: "3", journal_seq: "3", type: "commit", reason: "收紧来源核验", definition_digest: "sha256:3" },
      { revision: "1", journal_seq: "1", type: "seed", reason: null, definition_digest: "sha256:1" },
    ] } }));
  await page.route((url) => url.pathname === "/v1/graph/revert", (route) => route.fulfill({ json: { committed: true } }));
  await page.route("**/v1/system/role-map", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify(m8RoleMapFixture) }));
  await page.route("**/v1/team/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/tree") && route.request().method() === "GET") {
      await route.fulfill({ contentType: "application/json", body: JSON.stringify(m8TeamTreeFixture) });
      return;
    }
    // The roster is the accepted tree's members (what the server projects), plus the pending candidate.
    if (path.endsWith("/roster") && route.request().method() === "GET") {
      await route.fulfill({ json: teamRosterFromTree(m8TeamTreeFixture, [M8_CANDIDATE]) });
      return;
    }
    // Space authorities (`mockSpaceAuthorities`) own the resources and drafts reads.
    if (route.request().method() === "GET" && /\/v1\/team\/(resources|drafts)$/.test(path)) {
      await route.fallback();
      return;
    }
    if (path.endsWith("/draft-graph/review")) {
      const request = route.request().postDataJSON() as { draft_id: string };
      await route.fulfill({ json: {
        ok: true, draft_id: request.draft_id,
        review: {
          schema: "oc.team-graph-review/v1", proposal_id: request.draft_id,
          review_digest: "sha256:fixture-review", subject_digest: "sha256:fixture-subject",
          release_digest: "sha256:fixture-release", evaluation: { state: "reviewed" },
        },
      } });
      return;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, decision: "team-write", audit: { state: "recorded", receipt_id: "m8-team-write" } }) });
  });
}

export const m9LeaseFixture = {
  lease_id: "lease-305", project: "algorithm_practice", task_id: "305", attempt_no: 2, state: "waiting_human",
  expires_at: "2026-09-04T14:15:00+08:00",
  holder: { agent: "claude", label: "Claude Code · Singapore 2", key: "agent-claude-studio" },
  control: { desired: "wait", note: "", pause_reason: "", revision: 1 }, control_delivered: true,
  question: { id: "q-305", text: "先复盘哪一道题？", options: ["最长递增子序列", "编辑距离"], asked_at: "2026-09-04T13:58:00+08:00" },
  answer: null,
  last_progress: { summary: "已整理三道题的四段耗时", at: "2026-09-04T13:55:00+08:00", percent: 40 },
  close: null, created_at: "2026-09-04T13:30:00+08:00", updated_at: "2026-09-04T13:58:00+08:00",
};

const m9EarlierLease = {
  ...m9LeaseFixture, lease_id: "lease-305-1", attempt_no: 1, state: "expired", question: null,
  control: { desired: "stop", note: "", pause_reason: "", revision: 0 }, last_progress: null,
  close: { reason: "expired", detail: "租约到期未续", at: "2026-09-04T12:00:00+08:00" },
  created_at: "2026-09-04T11:00:00+08:00", updated_at: "2026-09-04T12:00:00+08:00",
};

/** `GET /v1/work/lease` for Task 305 (a held Task waiting on a question); every other Task is unheld. */
export async function mockLeaseApi(page: Page, initial: Record<string, unknown> | null = m9LeaseFixture) {
  let lease: Record<string, unknown> | null = initial ? structuredClone(initial) : null;
  const timeline = [
    { event_id: "ev-1", lease_id: "lease-305", kind: "claimed", actor: "agent-claude-studio", summary: "领取 Task #305", detail: {}, created_at: "2026-09-04T13:30:00+08:00" },
    { event_id: "ev-2", lease_id: "lease-305", kind: "progress", actor: "agent-claude-studio", summary: "已整理三道题的四段耗时", detail: {}, created_at: "2026-09-04T13:55:00+08:00" },
    { event_id: "ev-3", lease_id: "lease-305", kind: "asked", actor: "agent-claude-studio", summary: "先复盘哪一道题？", detail: {}, created_at: "2026-09-04T13:58:00+08:00" },
  ];
  await page.route((url) => url.pathname === "/v1/work/lease", (route) => {
    const params = new URL(route.request().url()).searchParams;
    const taskId = params.get("task_id") ?? "";
    const held = taskId === "305" ? lease : null;
    const open = held && ["active", "waiting_human"].includes(String(held.state));
    return route.fulfill({ json: {
      project: "algorithm_practice", task_id: taskId, task_status: open ? "running" : "blocked",
      lease: open ? held : null,
      attempts: taskId === "305" ? [...(held ? [held] : []), m9EarlierLease] : [],
      timeline: taskId === "305" ? timeline : [], observed_at: "2026-09-04T14:00:00+08:00",
    } });
  });
  await page.route("**/v1/work/lease/control", (route) => {
    const body = route.request().postDataJSON() as { action: string; note?: string };
    if (!lease) return route.fulfill({ status: 404, json: { detail: "this Task has no live lease" } });
    const control = lease.control as Record<string, unknown>;
    const revision = Number(control.revision) + 1;
    if (body.action === "stop") lease = { ...lease, state: "revoked", close: { reason: "revoked", detail: body.note ?? "Stopped by a person", at: "2026-09-04T14:01:00+08:00" } };
    else if (body.action === "pause") lease = { ...lease, control: { ...control, desired: "pause", pause_reason: body.note ?? "", revision }, control_delivered: false };
    else if (body.action === "resume") lease = { ...lease, control: { ...control, desired: "continue", pause_reason: "", revision }, control_delivered: false };
    else lease = { ...lease, control: { ...control, note: body.note ?? "", revision }, control_delivered: false };
    timeline.push({ event_id: `ev-${timeline.length + 1}`, lease_id: "lease-305", kind: body.action === "stop" ? "revoked" : "control", actor: "e2e", summary: body.note || body.action, detail: {}, created_at: "2026-09-04T14:01:00+08:00" });
    return route.fulfill({ json: { ok: true, lease } });
  });
  await page.route("**/v1/work/lease/answer", (route) => {
    const body = route.request().postDataJSON() as { answer: string; question_id?: string };
    if (!lease || lease.state !== "waiting_human") return route.fulfill({ status: 404, json: { detail: "this Task has no open question" } });
    lease = { ...lease, state: "active", question: null, control: { ...(lease.control as Record<string, unknown>), desired: "continue" },
      answer: { question_id: body.question_id ?? "q-305", text: body.answer, answered_by: "e2e", answered_at: "2026-09-04T14:01:00+08:00", delivered: false } };
    timeline.push({ event_id: `ev-${timeline.length + 1}`, lease_id: "lease-305", kind: "answered", actor: "e2e", summary: body.answer, detail: {}, created_at: "2026-09-04T14:01:00+08:00" });
    return route.fulfill({ json: { ok: true, lease } });
  });
}

export const m9DispatchFixture = {
  paused: false,
  control: { scope: "tenant", paused: false, revision: 1, note: null, updated_by: null, updated_at: null },
  projects: [
    { project: "algorithm_practice", paused: false, accepting: true, waiting: 2, oldest_waiting_task: "work://task/306" },
    { project: "focus", paused: true, accepting: false, waiting: 1, oldest_waiting_task: "work://task/12" },
  ],
  held: [m9LeaseFixture],
  agents: [
    { agent_key: "agent-claude-studio", agent: "claude", label: "Claude Code · Singapore 2",
      projects: ["algorithm_practice"], state: "on_call", wake_level: "hosted",
      last_seen_at: "2026-09-04T13:40:00+08:00", idle_seconds: 1200, registered: true, client_id: "oc-hand-claude" },
    { agent_key: "agent-codex-laptop", agent: "codex", label: "Codex",
      projects: [], state: "needs_reminder", wake_level: "human",
      last_seen_at: null, idle_seconds: null, registered: true, client_id: "oc-hand-codex" },
  ],
  machines: [] as unknown[],
  settings: { lease_seconds: 900, report_every_seconds: 300, unclaimed_after_seconds: 3600 },
  observed_at: "2026-09-04T14:00:00+08:00",
};

/** `GET /v1/work/dispatch` with its pause command; a global pause is allowed unless `ownerOnly`. */
export async function mockDispatchApi(page: Page, dispatch: typeof m9DispatchFixture = m9DispatchFixture, options: { readonly ownerOnly?: boolean } = {}) {
  let state = structuredClone(dispatch) as typeof m9DispatchFixture;
  await page.route((url) => url.pathname === "/v1/work/dispatch", (route) => route.fulfill({ json: state }));
  await page.route("**/v1/work/dispatch/pause", (route) => {
    const body = route.request().postDataJSON() as { paused: boolean; project?: string };
    if (!body.project && options.ownerOnly) return route.fulfill({ status: 403, json: { detail: "only an owner may pause dispatch everywhere" } });
    if (body.project) state = { ...state, projects: state.projects.map((row) => row.project === body.project ? { ...row, paused: body.paused, accepting: !body.paused && !state.paused } : row) };
    else state = { ...state, paused: body.paused, control: { ...state.control, paused: body.paused, revision: state.control.revision + 1 } };
    return route.fulfill({ json: { ok: true, control: { ...state.control, scope: body.project ? `project:${body.project}` : "tenant", paused: body.paused } } });
  });
}

const m9KnowledgeRun = {
  schema_version: "oc.reconciliation-view/1", run_ref: `rrun_${"1".repeat(32)}`,
  owner_ref: "principal://e2e", idempotency_key: "fixture-request",
  selector: { kind: "upload" },
  scope: { max_sessions: 20, max_items_per_session: 100, kinds: ["human", "assistant"] },
  target_policy: { project_ref: "project://algorithm_practice", team_candidate: null },
  state: "awaiting_review", revision: 2,
  source_summary: [{ source_ref: "upload://fixture-conversation", title: "DP 复盘会话", candidate_items: 2 }],
  candidate_coverage: { "upload://fixture-conversation": ["evidence-1", "evidence-2"] },
  plan_digest: "a".repeat(64), allowed_decisions: ["approve_exact", "dismiss", "abort"], receipts: [],
  created_at: "2026-11-05T08:00:00Z", updated_at: "2026-11-05T08:00:01Z",
  plan: { schema_version: "oc.reconcile-plan/1", plan_ref: `rplan_${"2".repeat(32)}`,
    run_ref: `rrun_${"1".repeat(32)}`, plan_digest: "a".repeat(64), created_at: "2026-11-05T08:00:01Z",
    candidate_coverage: { "upload://fixture-conversation": ["evidence-1", "evidence-2"] },
    operations: [{ operation_id: `rop_${"3".repeat(32)}`, owner: "project", action: "write_project_context",
      target_ref: `project://algorithm_practice/context/resources/agent-context/rrun_${"1".repeat(32)}.md`,
      payload: {}, evidence_refs: ["evidence-1", "evidence-2"], reason: "沉淀明确选择的 Agent 上下文" }] },
} as const;

export const m9AgentKnowledgeFixture = {
  schema_version: "oc.agent-knowledge/1", observed_at: "2026-11-05T08:00:00Z", availability: "upload-only",
  projects: [{ slug: "algorithm_practice", title: "algorithm_practice" }], runs: [],
} as const;

export async function mockM9AgentApi(page: Page) {
  let knowledgeRun: Record<string, unknown> | null = null;
  await page.route("**/v1/reconciliation/overview?*", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    ...m9AgentKnowledgeFixture, runs: knowledgeRun ? [knowledgeRun] : [],
  }) }));
  await page.route("**/v1/reconciliation/request", (route) => {
    knowledgeRun = structuredClone(m9KnowledgeRun) as unknown as Record<string, unknown>;
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(knowledgeRun) });
  });
  await page.route("**/v1/reconciliation/{run?*,decision,resume}", (route) => {
    if (!knowledgeRun) knowledgeRun = structuredClone(m9KnowledgeRun) as unknown as Record<string, unknown>;
    if (route.request().url().endsWith("/decision")) {
      knowledgeRun = { ...knowledgeRun, state: "finalized", revision: 3, allowed_decisions: [],
        receipts: [{ operation_id: `rop_${"3".repeat(32)}`, outcome: "ok", result: { ref: "project://algorithm_practice/context/resources/agent-context/update.md" } }] };
    }
    return route.fulfill({ contentType: "application/json", body: JSON.stringify(knowledgeRun) });
  });
  // Sessions: one Claude Code session waits for the person (its plan is the run above), one is archived.
  const claude = { client_id: "oc-hand-claude", label: "Claude Code · Singapore 2", kind: "agent", agent_key: "agent-claude-studio" };
  const sessions = () => {
    const decided = knowledgeRun?.state === "finalized";
    return [
      { session_ref: `rrun_${"1".repeat(32)}`, title: "DP 复盘会话", session_at: "2026-11-05T08:00:00Z", agent: claude,
        project: "algorithm_practice", summary: "比较三道题的状态定义耗时", outputs: [{ kind: "page", ref: null, title: "复盘", state: decided ? "written" : "planned" }],
        status: decided ? "archived" : "pending", status_label: decided ? "已归档" : "待你批准", state: decided ? "finalized" : "awaiting_review",
        plan_digest: "a".repeat(64), allowed_decisions: decided ? [] : ["approve_exact", "dismiss", "abort"],
        created_at: "2026-11-05T08:00:00Z", updated_at: "2026-11-05T08:00:01Z" },
      { session_ref: `rrun_${"4".repeat(32)}`, title: "随手问的 Git 用法", session_at: "2026-11-01T08:00:00Z", agent: claude,
        project: null, summary: "没有值得留下的内容", outputs: [], status: "not_archived", status_label: "不归档", state: "dismissed",
        plan_digest: null, allowed_decisions: [], created_at: "2026-11-01T08:00:00Z", updated_at: "2026-11-01T08:00:00Z" },
    ];
  };
  await page.route((url) => url.pathname === "/v1/reconciliation/sessions", (route) => {
    const client = new URL(route.request().url()).searchParams.get("client_id") ?? "";
    const rows = sessions().filter((row) => !client || row.agent.client_id === client);
    return route.fulfill({ json: { schema_version: "oc.agent-sessions/1", client_id: client || null, agent_key: null, count: rows.length, sessions: rows } });
  });
  await page.route((url) => url.pathname === "/v1/agent/self", (route) => {
    const client = new URL(route.request().url()).searchParams.get("client_id") ?? "";
    const known = client === "oc-hand-claude";
    return route.fulfill({ json: { schema_version: "oc.agent-self-description/1", client_id: client, agent_key: known ? "agent-claude-studio" : "",
      path: "agents/agent-claude-studio/self.md", exists: known, text: "", skills: known ? "代码评审、写测试、前端设计" : "",
      connections: known ? "GitHub、浏览器、这台电脑的文件" : "", etag: known ? "self-1" : null, modified_at: known ? "2026-11-04T08:00:00Z" : null } });
  });
  await mockDispatchApi(page);
}

export async function mockM6TodayApi(page: Page) {
  const identity = "msg_0123456789abcdef01234567";
  const message = {
    schema: "oc.message/1", message_id: identity, ref: `message://${identity}`,
    recipient_ref: "principal://e2e", producer_id: "operations.health",
    source_event_key: "fixture-health", message_type: "operations.component.red",
    kind: "action_required", priority: "high", summary: "决定是否调整动态规划训练配比",
    instruction: "核对三道题的状态定义耗时，再记录判断。",
    subject_refs: ["project://algorithm_practice"], evidence_refs: ["project://algorithm_practice/context/resources/notes.md"],
    completion_policy: "source", state: "open", occurred_at: "2026-09-01T20:30:00+08:00",
    received_at: "2026-09-01T20:30:01+08:00", resolved_at: null, withdrawn_at: null,
    withdraw_reason: null, revision: 1, payload_digest: "a".repeat(64),
  } as const;
  let disposition: Record<string, unknown> | null = null;
  await page.route("**/v1/notifications/capabilities", (route) => route.fulfill({ json: { ok: true, configured: false, public_key: "", minimum_severities: ["high", "critical"] } }));
  await page.route("**/v1/notifications/subscriptions", (route) => route.fulfill({ json: { ok: true, subscriptions: [] } }));
  await page.route("**/v1/messages/*/*", async (route) => {
    const request = route.request();
    const operation = /\/(read|snooze|acknowledge)$/.exec(new URL(request.url()).pathname)?.[1];
    if (request.method() === "POST" && operation) {
      disposition = { schema: "oc.message-disposition/1", message_ref: message.ref,
        principal_ref: message.recipient_ref, read_at: "2026-09-01T21:00:00+08:00",
        snoozed_until: operation === "snooze" ? "2026-09-01T23:00:00+08:00" : null,
        acknowledged_at: null, updated_at: "2026-09-01T21:00:00+08:00", revision: 1 };
      return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true,
        schema: "oc.message-view/1", changed: true, replayed: false, receipt_ref: "message-receipt://fixture",
        message, disposition, effective_disposition: operation === "snooze" ? "snoozed" : "read",
        observed_at: "2026-09-01T21:00:00+08:00" }) });
    }
    return route.fallback();
  });
  const view = () => ({ schema: "oc.message-view/1", message, disposition,
    effective_disposition: disposition ? (disposition.snoozed_until ? "snoozed" : "read") : "unread",
    observed_at: "2026-09-01T21:00:00+08:00" });
  await page.route("**/v1/messages?*", async (route) => {
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true,
      schema: "oc.message-page/1", messages: [view()], next_cursor: null,
      source: { ok: true, state: "ready", owner: "message" } }) });
  });
  // 自动化: the same message as the person sees it, with its type and who it waits for.
  const hubMessage = () => ({ ...view(), type: { id: "alert", name: "系统告警", handling: "tell" },
    module: "system", waiting_on: "you", unseen: false, decision: null });
  let seat: Record<string, unknown> | null = null;
  let definition = { ...hubDefinitionFixture };
  const modules = () => ({ ...quietModules, system: { waiting: 1, unseen: 0 }, project: { waiting: 0, unseen: 1 } });
  await page.route("**/v1/attention", (route) => route.fulfill({ json: {
    ...quietAttentionFixture, items: [hubMessage()], waiting: 1, modules: modules() } }));
  let intent: { agent: string; expires_at: string } | null = null;
  await page.route("**/v1/automation/overview", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.automation-overview/2", seat,
    health: seat ? (seat.state === "paused" ? "paused" : "waiting") : "none",
    interval_seconds: null, expected_interval_seconds: 300, definition,
    counts: { you: 1, router: 0, work: 0, unseen: 1 }, modules: modules(),
    candidates: [
      { client_id: "oc-hand-muse", label: "Muse", agent: "muse", last_seen_at: "2026-09-01T20:50:00+08:00", is_router: seat?.client_id === "oc-hand-muse" },
      { client_id: "oc-hand-studio-mac", label: "studio-mac", agent: "codex", last_seen_at: null, is_router: false },
    ],
    agents: [{ id: "openclaw", name: "OpenClaw", verified: false }, { id: "hermes", name: "Hermes", verified: false }, { id: "other", name: "其他 Agent", verified: false }],
    sentence: "请把你自己接入我的 OC 并替我值守。① 把 {endpoint} 添加为名为 oc 的 MCP 服务。",
    duty_sentence: "请用 OC 的 automation/router 替我值守：先签到（check-in）。",
    fix_sentence: "用 OC 的 automation/router 签到，并确认每 5 分钟回来一次的定时还在运行。",
    intent, recent: [], observed_at: "2026-09-01T21:00:00+08:00" } }));
  await page.route("**/v1/automation/seat/intent", (route) => {
    const agent = (route.request().postDataJSON() as { agent: string }).agent;
    intent = { agent, expires_at: "2026-09-01T21:30:00+08:00" };
    return route.fulfill({ json: { ok: true, intent, sentence: `请把你自己接入我的 OC 并替我值守（${agent}）。① 把 {endpoint} 添加为名为 oc 的 MCP 服务。` } });
  });
  await page.route("**/v1/automation/schedules", (route) => route.fulfill({ json: {
    ok: true, schema: "oc.automation-schedules/1", schedules: [], missed_last_day: 0,
    hosting_online: false, router: seat ? "waiting" : "none", observed_at: "2026-09-01T21:00:00+08:00" } }));
  await page.route("**/v1/automation/messages?*", (route) => {
    const filter = new URL(route.request().url()).searchParams.get("filter") ?? "you";
    const messages = filter === "you" || filter === "all" || filter === "open" ? [hubMessage()] : [];
    return route.fulfill({ json: { ok: true, schema: "oc.automation-messages/1", messages, count: messages.length,
      truncated: false, observed_at: "2026-09-01T21:00:00+08:00" } });
  });
  await page.route("**/v1/automation/message?*", (route) => route.fulfill({ json: { ok: true, ...hubMessage(), decisions: [] } }));
  await page.route("**/v1/automation/seat", (route) => {
    const body = route.request().postDataJSON() as { client_id: string; label: string; agent: string };
    seat = { schema: "oc.automation-seat/1", principal_ref: "principal://e2e", ...body, state: "on",
      created_at: "2026-09-01T21:00:00+08:00", updated_at: "2026-09-01T21:00:00+08:00",
      last_check_in_at: null, last_wake_at: null, revision: 1 };
    return route.fulfill({ json: { ok: true, changed: true, seat } });
  });
  await page.route("**/v1/automation/seat/state", (route) => {
    seat = { ...seat, state: (route.request().postDataJSON() as { state: string }).state };
    return route.fulfill({ json: { ok: true, changed: true, seat } });
  });
  await page.route("**/v1/automation/seat/remove", (route) => { seat = null; return route.fulfill({ json: { ok: true, changed: true, seat: null } }); });
  await page.route("**/v1/automation/definition", (route) => {
    if (route.request().method() !== "POST") return route.fulfill({ json: { ok: true, definition } });
    const { base_version: _base, ...draft } = route.request().postDataJSON() as Record<string, unknown>;
    definition = { ...definition, ...draft, version: definition.version + 1, previous: definition.version || null,
      saved_at: "2026-09-01T21:05:00+08:00", saved_by: "principal://e2e" } as typeof definition;
    return route.fulfill({ status: 201, json: { ok: true, changed: true, definition } });
  });
  await page.route("**/v1/automation/definitions", (route) => route.fulfill({ json: { ok: true, definitions: definition.version ? [
    { version: definition.version, previous: definition.previous, saved_at: definition.saved_at, saved_by: definition.saved_by, autonomy: definition.autonomy, digest: definition.digest },
  ] : [] } }));
}

/** What a person has before they save anything: the built-in types, relay only. */
export const hubDefinitionFixture = {
  schema: "oc.automation-definition/1", principal_ref: "principal://e2e", version: 0,
  previous: null as number | null, saved_at: null as string | null, saved_by: null as string | null,
  direction: "", talk: "一句话说清，不超过 100 字。", notes: "", autonomy: "relay", digest: "d".repeat(64),
  types: [
    { id: "waiting", name: "等我回答", when: "有 Agent 在等我回答问题，或有内容等我确认。", sources: ["work.lease.waiting"], handling: "tell", project: "" },
    { id: "blocked", name: "执行受阻", when: "任务卡住了，或者很久没有 Agent 来领。", sources: ["work.lease.blocked"], handling: "tell", project: "" },
    { id: "alert", name: "系统告警", when: "OC 自己的某个部分出了问题。", sources: ["operations.component.red"], handling: "tell", project: "" },
    { id: "unclassified", name: "未分类", when: "不属于上面任何一类。", sources: [], handling: "tell", project: "" },
  ],
};

export async function mockM6KnowledgeSystemApi(page: Page) {
  // Account credentials: one program credential plus the admitted client Machines
  // that Agent connections join to Provider Hosts.
  const hands: Record<string, unknown>[] = [
    { label: "studio-mac", engine: "codex", kind: "hand", issued_at: "2026-09-01T10:00:00+08:00", last_seen: "2026-09-01T20:50:00+08:00", revoked: false },
    ...["singapore-2", "beijing-public-host", "new-studio"].map((name) => ({
      label: `client-${name}`, engine: "client", kind: "client", machine_ref: `machine://${name}`,
      issued_at: "2026-09-01T10:00:00+08:00", last_seen: name === "new-studio" ? null : "2026-09-05T07:45:00Z", revoked: false,
    })),
  ];
  await page.route("**/v1/account/access", (route) => route.fulfill({ json: {
    ok: true, tenant_id: "oc", principal_id: "e2e", tenant_role: "owner",
    capabilities: ["account.manage", "automation.manage"],
    access_revision: 1, permission_revision: 1,
    memberships: [{ scope_kind: "tenant", scope_ref: "tenant://oc", role: "owner", revision: 1 }],
  } }));
  await page.route("**/v1/account/hands", async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { label: string; engine: string };
      hands.push({ label: body.label, engine: body.engine, issued_at: "2026-09-01T21:06:00+08:00", last_seen: "", revoked: false });
      return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ ok: true, label: body.label, engine: body.engine, token: "fixture-secret" }) });
    }
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ hands }) });
  });
  await page.route("**/v1/account/hands/*", (route) => {
    const label = decodeURIComponent(new URL(route.request().url()).pathname.split("/").at(-1) ?? "");
    const hand = hands.find((item) => item.label === label); if (hand) hand.revoked = true;
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true, note: "已撤销；最多 60 秒完全失效。" }) });
  });
  // 已允许 on Agent › 接入新 Agent revokes one device session or older program key.
  await page.route("**/v1/account/credentials/*/*", (route) => {
    const label = decodeURIComponent(new URL(route.request().url()).pathname.split("/").at(-1) ?? "");
    const hand = hands.find((item) => item.label === label); if (hand) hand.revoked = true;
    return route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) });
  });
  await page.route("**/v1/storage/health", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ available: true, stale: true, generated_at: "2026-09-01T20:00:00+08:00", age_seconds: 3900, ok: false, items: { beijing: { available: true, ok: false, metrics: { mount_ok: true, usage_percent: 94 }, target_ref: "infra://storage/beijing" }, archive: { available: false, ok: null, metrics: {} } }, summary: { total: 2, healthy: 0, unhealthy: 1, unavailable: 1 } }) }));
  // The contract fixture is not run by the installed runtime, so it has no access address to manage.
  await page.route("**/v1/system/address", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({
    schema: "oc.instance-address/1", managed: false, placement: null, public_host: null, address_kind: null, origin: null,
    pending_host: null, certificate: null, last_change: null, can_change: false,
  }) }));
  await page.route("**/v1/system/update", (route) => route.fulfill({ json: {
    schema: "oc.instance-update/1", managed: false, automatic: false,
    current_release: null, current_version: null, phase: "idle", can_update: false,
  } }));
}

export async function mockReportedAutomationApi(page: Page) {
  const provider = { ref: "resident-provider://external-fixture", kind: "external", display_name: "External Agent", state: "degraded", control_mode: "agent-reported", offers: ["automation.schedule"], supported_actions: ["read"], observed_at: "2026-09-04T12:00:00+08:00", freshness: { state: "stale", ttl_seconds: 60 } };
  const job = { ref: "resident-automation://external-fixture/daily-review", provider_ref: provider.ref, name: "每日复盘", state: "enabled", enabled: true, trigger: { type: "schedule", expression: "0 21 * * *", display: "每天 21:00" }, instruction_available: true, next_run_at: null, last_run_at: "2026-09-03T21:00:00+08:00", last_status: "completed", revision: "rev-reported", control_mode: "agent-reported", supported_actions: ["read"], observed_at: provider.observed_at, freshness: provider.freshness };
  await page.route("**/v1/resident/{providers,automations?*}", (route) => route.fulfill({ json: { schema: "oc.resident-automation-page/1", observed_at: provider.observed_at, providers: [provider], automations: [job], partial: true, sources: [] } }));
  await page.route("**/v1/resident/automation?*", (route) => route.fulfill({ json: { ...job, instruction: "复盘今日事实、判断和下一步。", instruction_kind: "agent", context_refs: ["project://one-creator"], output_policy: { mode: "local" }, runtime_overrides: {}, last_error: null } }));
  await page.route("**/v1/resident/automation-runs?*", (route) => route.fulfill({ json: { schema: "oc.resident-runs/1", automation_ref: job.ref, runs: [], total: 0, next_cursor: null } }));
}
