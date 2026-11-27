import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { parse as parseYaml } from "yaml";
import {
  SURFACE_MANIFEST,
  buildProjectTree,
  canonicalizeRoute,
  filterProjectTree,
  patchRoute,
  projectBreadcrumb,
  resolveSurface,
  validateSurfaceManifest,
} from "../../frontend-core/src/index";
import { createPreferencesStore, createWorkspaceUiStore, persistenceKey, type KeyValueStorage } from "../../workspace/src/state/index";
import { m5SpacePageFixture, mockM5Api, mockProbeApi } from "./fixtures";
import { handbookLink } from "../../workspace/src/app/handbook";
import { ACCOUNT_HOME_PATH, PRODUCT_NAME, WORKSPACE_HOME_PATH, WORKSPACE_NAME } from "../../workspace/src/platform/product-entry";
import { managedTeamTreeFixture } from "../../contract/fixtures/managed-team-tree.mjs";
import { parseManagedTeamTree } from "../../contract/team-tree";
import { buildTeamGraph } from "../../workspace/src/surfaces/operations/team-graph";
import { operationsQueries } from "../../workspace/src/query/operations.queries";
import { operationsApi } from "../../workspace/src/query/operations.api";
import { queryKeys } from "../../workspace/src/query/keys";
import { QueryClient, QueryObserver } from "@tanstack/react-query";
test("idempotent tree expansion does not cascade state updates through layout consumers", () => {
  const store = createWorkspaceUiStore();
  let updates = 0;
  const unsubscribe = store.subscribe(() => { updates += 1; });
  store.getState().setNodeExpanded("node-a", true);
  store.getState().setNodeExpanded("node-a", true);
  expect(updates).toBe(1);
  store.getState().setNodeExpanded("node-a", false);
  store.getState().setNodeExpanded("node-a", false);
  expect(updates).toBe(2);
  unsubscribe();
});

test("the product entry keeps account settings and private Workspace distinct", () => {
  expect(PRODUCT_NAME).toBe("ContextOctopus");
  expect(ACCOUNT_HOME_PATH).toBe("/account");
  expect(WORKSPACE_NAME).toBe("Workspace");
  expect(WORKSPACE_HOME_PATH).toBe("/cockpit");
  expect(canonicalizeRoute(ACCOUNT_HOME_PATH).href).toBe(ACCOUNT_HOME_PATH);
  expect(canonicalizeRoute(WORKSPACE_HOME_PATH).href).toBe(WORKSPACE_HOME_PATH);
});

test("managed Team projection keeps stable node identity and exact returned version refs", () => {
  const before = buildTeamGraph(parseManagedTeamTree(managedTeamTreeFixture()))!;
  const after = buildTeamGraph(parseManagedTeamTree(managedTeamTreeFixture(true)), m5SpacePageFixture.team.portal)!;
  expect(before.rootId).toBe("role:oc.runtime.team-fixture:team-id");
  expect(after.rootId).toBe(before.rootId);
  const worker = after.byId.get("role:oc.runtime.team-fixture:profile-id")!;
  expect(worker.label).toBe("renamed");
  expect(worker.portalRole?.name).toBe("worker");
  expect(worker.members.map((member) => member.name)).toEqual(["procedure", "extra"]);
  expect(worker.members.every((member) => member.refs.every((ref) => ref.includes(managedTeamTreeFixture(true).view.generation_uuid)))).toBe(true);
  expect(worker.objectRef).toBe(managedTeamTreeFixture(true).roster[0]!.graph_version.reference);
  expect(worker.members.every((member) => member.metadataOnly)).toBe(true);
  expect(after.counts.uniqueMcp).toBe(0);
  expect(operationsQueries.teamTree().staleTime).toBe(0);
  expect(operationsQueries.teamTree().gcTime).toBe(0);
});

test("wrong actor clears accepted Team data and every other business query, not the identity probe", async () => {
  const client = new QueryClient();
  const original = operationsApi.teamTree;
  const tree = managedTeamTreeFixture();
  client.setQueryData(queryKeys.probe.principal(), {
    login_required: true, authed: true, user: "actor", principal: { kind: "account", id: "actor" },
  });

  client.setQueryData(queryKeys.operations.teamTree(), tree);
  client.setQueryData(["space", "page"], { private: "old actor data" });
  operationsApi.teamTree = async () => ({ ...tree, view: { ...tree.view, actor_id: "other" } });
  try {
    await expect(client.fetchQuery(operationsQueries.teamTree())).rejects.toThrow("actor differs");
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
    expect(client.getQueryData(queryKeys.operations.teamTree())).toBeUndefined();
    expect(client.getQueryData(["space", "page"])).toBeUndefined();
    expect(client.getQueryData(queryKeys.probe.principal())).toBeTruthy();
  } finally {
    operationsApi.teamTree = original;
    client.clear();
  }
});

test("wrong actor clears an active ancestor without detaching its observer or leaving pending", async () => {
  const client = new QueryClient();
  const original = operationsApi.teamTree;
  const tree = managedTeamTreeFixture();
  client.setQueryData(queryKeys.probe.principal(), {
    login_required: true, authed: true, user: "actor", principal: { kind: "account", id: "actor" },
  });
  client.setQueryData(["space", "page"], { private: "old actor data" });
  const parent = new QueryObserver(client, {
    queryKey: ["space", "page"], staleTime: Infinity,
    queryFn: async () => ({ fresh: "owner-authorized response" }),
  });
  const unsubscribe = parent.subscribe(() => {});
  const originalQuery = client.getQueryCache().find({ queryKey: ["space", "page"] });
  operationsApi.teamTree = async () => ({ ...tree, view: { ...tree.view, actor_id: "other" } });
  try {
    await expect(client.fetchQuery(operationsQueries.teamTree())).rejects.toThrow("actor differs");
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
    expect(client.getQueryCache().find({ queryKey: ["space", "page"] })).toBe(originalQuery);
    expect(parent.getCurrentResult().data).toEqual({ fresh: "owner-authorized response" });
    expect(parent.getCurrentResult().isError).toBe(false);
    expect(parent.getCurrentResult().isPending).toBe(false);
  } finally {
    operationsApi.teamTree = original;
    unsubscribe();
    client.clear();
  }
});

test("Project tree keeps visible children, detects broken hierarchy and derives paths", () => {
  const projects = [
    { slug: "child", title: "Child", parent: "root", types: ["goal"], tags: [] },
    { slug: "root", title: "Root", tags: [] },
    { slug: "hidden-parent-child", title: "Visible child", parent: "not-authorized", tags: [] },
    { slug: "cycle-a", title: "Cycle A", parent: "cycle-b", tags: [] },
    { slug: "cycle-b", title: "Cycle B", parent: "cycle-a", tags: [] },
    { slug: "root", title: "Duplicate must not replace authority order", tags: [] },
  ];
  const tree = buildProjectTree(projects);
  expect(tree.duplicateSlugs).toEqual(["root"]);
  expect(tree.roots.map((node) => node.project.slug)).toEqual(["cycle-a", "cycle-b", "root", "hidden-parent-child"]);
  expect(tree.roots.find((node) => node.project.slug === "hidden-parent-child")?.detached).toBe(true);
  expect(tree.roots.filter((node) => node.cyclic).map((node) => node.project.slug)).toEqual(["cycle-a", "cycle-b"]);
  expect(projectBreadcrumb(tree, "child").map((project) => project.slug)).toEqual(["root", "child"]);
  const filtered = filterProjectTree(
    tree.roots, "goal",
    (project) => `${project.title} ${(project.types ?? []).join(" ")} ${project.tags.join(" ")}`,
  );
  expect(filtered.map((node) => [node.project.slug, node.children.map((child) => child.project.slug)])).toEqual([["root", ["child"]]]);
});

interface RouteFixture { readonly id: string; readonly input: string; readonly canonical: string; readonly surface: string; }

test("every frozen route fixture canonicalizes and resolves without UI", async () => {
  const fixturePath = fileURLToPath(new URL("../migration/route-fixtures.json", import.meta.url));
  const payload = JSON.parse(await readFile(fixturePath, "utf8")) as { fixtures: RouteFixture[] };
  for (const fixture of payload.fixtures) {
    expect(canonicalizeRoute(fixture.input).href, fixture.id).toBe(fixture.canonical);
    expect(resolveSurface(fixture.input).surfaceId, fixture.id).toBe(fixture.surface);
  }
});

test("Surface manifest is complete, unique, portable and matches the control plane", async () => {
  expect(SURFACE_MANIFEST).toHaveLength(25);
  expect(validateSurfaceManifest(SURFACE_MANIFEST)).toEqual([]);
  expect(resolveSurface("/?v=agent&agent_view=execution").surfaceId).toBe("automation.running");
  expect(resolveSurface("/").surfaceId).toBe("projects.index");
  expect(canonicalizeRoute("/").href).toBe("/");
  const manifestPath = fileURLToPath(new URL("../surfaces.yaml", import.meta.url));
  const source = parseYaml(await readFile(manifestPath, "utf8")) as {
    surfaces: Array<{ id: string; floorplan: string; route_params: string[]; platforms: string[]; migration: string; status: string }>;
  };
  expect(SURFACE_MANIFEST.map(({ id, floorplan, routeParams, platforms, migration, support }) => ({
    id, floorplan, route_params: [...routeParams], platforms: [...platforms], migration, status: support,
  }))).toEqual(source.surfaces.map(({ id, floorplan, route_params, platforms, migration, status }) => ({
    id, floorplan, route_params, platforms, migration, status,
  })));
});

test("every product surface resolves to one same-origin handbook journey", () => {
  const expected = new Map<string, string>([
    ["automation.router", "06-daily-loop.html"],
    ["automation.messages", "06-daily-loop.html"],
    ["automation.running", "09-automatic-work.html"],
    ["automation.schedules", "10-agent-and-automation.html"],
    ["agent.connections", "02-connect-machine.html"],
    ["agent.connect", "02-connect-machine.html"],
    ["projects.index", "04-project.html"],
    ["projects.overview", "04-project.html"],
    ["projects.types", "04-project.html"],
    ["team.roles", "12-team.html"],
    ["team.object", "12-team.html"],
    ["team.market", "12-team.html"],
    ["user.inbox", "01-account.html"],
    ["user.sent", "01-account.html"],
    ["user.account", "01-account.html"],
    ["user.bindings", "01-account.html"],
    ["work.board", "07-plan-and-track-work.html"],
    ["work.dag", "07-plan-and-track-work.html"],
    ["system.overview", "14-owner-administration.html"],
    ["system.files", "11-information-and-knowledge.html"],
    ["system.members", "14-owner-administration.html"],
    ["app.settings", "13-recovery.html"],
    ["app.connection", "02-connect-machine.html"],
    ["system.health", "13-recovery.html"],
    ["system.architecture", "12-team.html"],
  ]);
  const route = canonicalizeRoute("/").snapshot;
  expect(expected.size).toBe(SURFACE_MANIFEST.length);
  for (const surface of SURFACE_MANIFEST) {
    const link = handbookLink(surface.id, route);
    expect(link.href, surface.id).toBe(`/handbook/${expected.get(surface.id)}`);
    expect(link.href, surface.id).not.toMatch(/github\.com|\.md$/);
  }
  expect(handbookLink("automation.schedules", canonicalizeRoute("/?v=agent&agent_view=automation").snapshot).href).toBe("/handbook/10-agent-and-automation.html");
  expect(handbookLink("system.overview", canonicalizeRoute("/?v=system&system=settings").snapshot).href).toBe("/handbook/14-owner-administration.html");
});

test("route patches apply the registered history policy", () => {
  // 信息集成 was retired; its old links land on the health page.
  expect(canonicalizeRoute("/?today_view=connections").href).toBe("/?v=system&system=health");
  expect(resolveSurface("/?v=assistant&assistant=capabilities").surfaceId).toBe("system.health");
  expect(canonicalizeRoute("/?v=onboarding&system=infra&axis=gap").href).toBe("/?v=system&system=health");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=machines").href).toBe("/?v=agent");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=add").href).toBe("/?v=agent");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=programs").href).toBe("/?v=agent&agent_view=connect");
  // 系统 moved from `v=onboarding` to `v=system`, now 主机: 概览 · 文件 · 成员 · 运行状态, no 设置 layer.
  expect(canonicalizeRoute("/?v=onboarding&connection_view=members").href).toBe("/?v=system&system=members");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=update").href).toBe("/?v=system");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=invalid").href).toBe("/?v=system");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=connected").href).toBe("/?v=system");
  expect(canonicalizeRoute("/?v=onboarding&system=health&connection_view=machines").href).toBe("/?v=system&system=health");
  expect(canonicalizeRoute("/?v=onboarding&system=health&health_view=connections").href).toBe("/?v=system&system=health");
  expect(canonicalizeRoute("/?v=system&system=settings&settings_view=members").href).toBe("/?v=system&system=members");
  expect(patchRoute("/?v=system", { settings_view: "address" })).toEqual({ href: "/?v=system&settings_view=address", history: "push" });
  expect(patchRoute("/?v=agent", { agent_view: "connect" })).toEqual({ href: "/?v=agent&agent_view=connect", history: "replace" });
  expect(patchRoute("/?v=automation", { automation_view: "messages" })).toEqual({ href: "/?v=automation&automation_view=messages", history: "replace" });
  expect(canonicalizeRoute("/?v=onboarding&connection_view=external-tools").href).toBe("/?v=system");
  expect(patchRoute("/?v=projects", { q: "agent" })).toEqual({
    href: "/?v=projects&q=agent",
    history: "replace",
  });
  expect(patchRoute("/?v=projects", { obj: "project:one" })).toEqual({
    href: "/?v=projects&obj=project%3Aone",
    history: "push",
  });
  // Team, architecture and infrastructure patch the live URL; the old map form still lands on the new view.
  expect(patchRoute("/?v=map&kind=team", { team_area: "build" }).href).toBe("/?v=team");
  expect(patchRoute("/?v=onboarding&system=architecture", { role_ref: "role:pm" }).href).toBe("/?v=system&system=architecture&role_ref=role%3Apm");
  expect(patchRoute("/?v=work&project=one", { task: "7" })).toEqual({ href: "/?v=work&project=one&task=7", history: "push" });
  expect(patchRoute("/?v=work&work_view=dag&task=7", { sel: "8" })).toEqual({ href: "/?v=work&work_view=dag&task=7&sel=8", history: "replace" });
  expect(canonicalizeRoute("/?v=map&kind=goals&area=learning&q=algorithm&f=active&obj=goal%3Afluency").href).toBe(
    "/?v=projects&tag=goal&obj=project%3Afluency&q=algorithm",
  );
  // The execution workbench left the product; every old execution link lands on 自动化 › 执行.
  for (const legacy of [
    "/?v=workbench&workbench=execution&session=s-1&entry=runtime.live",
    "/?v=agent&agent_view=execution&session=s-1&project=p-1&task=1&entry=today",
    "/?v=runtime&session=s-1",
  ]) expect(canonicalizeRoute(legacy).href).toMatch(/^\/\?v=automation&automation_view=running/);
  expect(canonicalizeRoute("/?v=agent&agent_view=automation&automation_view=projects&project=one").href).toBe(
    "/?v=automation&automation_view=schedules",
  );
  expect(canonicalizeRoute("/?v=onboarding&system=health&health_view=connections&source=host%3A%2F%2Fcore").href).toBe(
    "/?v=system&system=health&source=host%3A%2F%2Fcore",
  );
});

test("private browser light Project links preserve direct, refresh, Back and Forward restoration", async ({ page }) => {
  test.setTimeout(90_000);
  await mockProbeApi(page);
  await mockM5Api(page);
  await page.goto("/?v=projects");
  await expect(page).toHaveURL(/\/m\/library$/);
  await page.getByRole("article").filter({ has: page.getByRole("heading", { name: "algorithm_practice", exact: true }) })
    .getByRole("button", { name: "查看资料" }).click();
  await expect(page).toHaveURL(/\/m\/library\?project=algorithm_practice$/);
  await page.reload();
  await expect(page).toHaveURL(/\/m\/library\?project=algorithm_practice$/);
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(/\/m\/library$/);
  await page.evaluate(() => window.history.forward());
  await expect(page).toHaveURL(/\/m\/library\?project=algorithm_practice$/);
});

for (const entry of ["/setup", "/link"]) test(`machine ${entry} uses one focused OC login and reveals a paste-back code`, async ({ page }) => {
  let authed = false;
  await page.route("**/v1/me", (route) => route.fulfill({ json: {
    login_required: true, authed, user: authed ? "founder" : null,
    principal: authed ? { kind: "founder", id: "founder" } : null,
  } }));
  await page.route("**/v1/account/device-authorizations/ABCD-EFGH", async (route) => {
    const base = { ok: true, user_code: "ABCD-EFGH", agent: "pi", machine_ref: "machine://singapore-2", machine_label: "Singapore 2", expires_at: "2026-09-05T12:10:00Z", state: "pending" };
    await route.fulfill({ json: route.request().method() === "POST"
      ? { ...base, state: "approved", authorization_code: "JKLM-NPQR-STUV" }
      : base });
  });

  await page.goto(`${entry}?request=ABCD-EFGH`);
  await expect(page.getByRole("heading", { name: "登录并继续" })).toBeVisible();
  await expect(page.getByText("Cockpit Next")).toHaveCount(0);
  await expect(page.getByText("我有一个邀请码")).toHaveCount(0);
  await expect(page.getByText("Google 账号或邮箱")).toBeVisible();
  await expect(page.getByRole("link", { name: "登录并继续" })).toHaveAttribute(
    "href", `/v1/auth/start?return_to=${encodeURIComponent(`${entry}?request=ABCD-EFGH`)}`,
  );
  authed = true;
  await page.goto(`${entry}?request=ABCD-EFGH`);
  await expect(page.getByRole("heading", { name: "允许连接这台机器？" })).toBeVisible();
  await expect(page.getByText("Singapore 2")).toBeVisible();
  await expect(page.getByText("Pi", { exact: true })).toBeVisible();
  await expect(page.getByText("项目", { exact: true })).toHaveCount(0);
  await expect(page.getByText("ABCD-EFGH", { exact: true })).toBeVisible();
  // Declining is local: nothing is granted and the request is left to expire.
  await page.getByRole("button", { name: "不是我发起的" }).click();
  await expect(page.getByRole("heading", { name: "没有允许这次连接" })).toBeVisible();
  await page.getByRole("button", { name: "重新查看请求" }).click();
  await page.getByRole("button", { name: "允许连接" }).click();
  await expect(page.getByRole("heading", { name: "复制一次性验证码" })).toBeVisible();
  await expect(page.getByText("JKLM-NPQR-STUV", { exact: true })).toBeVisible();
});

test("server Edge CSP keeps API traffic on the same origin", async () => {
  // The Edge contract is served in-process by OC App.
  const edge = await readFile(fileURLToPath(new URL("../../../oc_app/hosts/service/web.py", import.meta.url)), "utf8");
  expect(edge).toContain("connect-src 'self'");
  expect(edge).not.toContain("_oc_desktop");
  expect(edge).not.toContain("panel:8787");
});

test("mobile Web app is installable and never caches Authority API responses", async () => {
  const root = new URL("../", import.meta.url);
  const manifest = JSON.parse(await readFile(new URL("public/manifest.webmanifest", root), "utf8")) as { name: string; display: string; start_url: string; icons: Array<{ sizes: string }> };
  const worker = await readFile(new URL("src/pwa/sw.js", root), "utf8");
  const policy = await readFile(new URL("src/pwa/policy.js", root), "utf8");
  const html = await readFile(new URL("index.html", root), "utf8");
  expect(manifest.display).toBe("standalone");
  expect(manifest.name).toBe("ContextOctopus Workspace");
  expect(manifest.start_url).toBe("/m");
  expect(manifest.icons.map((icon) => icon.sizes)).toEqual(["192x192", "512x512"]);
  expect(policy).toContain('path.startsWith("/v1/")');
  expect(policy).toContain('"kind"');
  expect(policy).toContain('"project"');
  expect(policy).toContain('"runtime_resource"');
  expect(worker).toContain("appShellNavigation(url)");
  expect(worker).toContain("precacheAndRoute(self.__WB_MANIFEST)");
  expect(worker).toContain('addEventListener("push"');
  expect(worker).toContain('addEventListener("notificationclick"');
  expect(worker).toContain('addEventListener("notificationclose"');
  expect(worker).toContain("showNotification");
  expect(worker).not.toMatch(/cache\.put\([^\n]*api/i);
  expect(html).toContain('rel="manifest"');
  expect(html).toContain("viewport-fit=cover");
});

test("workspace store factories are isolated", () => {
  const first = createWorkspaceUiStore();
  const second = createWorkspaceUiStore();
  first.getState().setNodeExpanded("node-a", true);
  first.getState().setDetailPaneSize(600);
  expect([...first.getState().expandedNodeIds]).toEqual(["node-a"]);
  expect([...second.getState().expandedNodeIds]).toEqual([]);
  expect(second.getState().detailPaneSize).toBe(420);
});

test("preference hydration accepts only versioned white-listed fields", () => {
  const values = new Map<string, string>();
  const storage: KeyValueStorage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => { values.set(key, value); },
    removeItem: (key) => { values.delete(key); },
  };
  const key = persistenceKey("next", "founder:1", "preferences", 1);
  values.set(key, JSON.stringify({
    version: 1,
    state: { theme: "dark", density: "compact", contextNavCollapsed: true, token: "must-not-hydrate" },
  }));
  const store = createPreferencesStore({ channel: "next", principalScope: "founder:1", storage });
  store.getState().hydrate();
  expect(store.getState()).toMatchObject({ theme: "dark", density: "compact", contextNavCollapsed: true, hydrated: true });
  expect(store.getState()).not.toHaveProperty("token");
  store.getState().setTheme("light");
  expect(JSON.parse(values.get(key) ?? "{}")).toEqual({
    version: 1,
    state: { theme: "light", density: "compact", contextNavCollapsed: true },
  });
});
