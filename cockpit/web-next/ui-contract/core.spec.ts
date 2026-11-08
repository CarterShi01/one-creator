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
import { normalizeProviderOrigin, providerOidcResumeUrl, providerSessionId, providerSessionUrl } from "../../workspace/src/platform/provider-boundary";
import { m5SpacePageFixture, mockM5Api, mockProbeApi } from "./fixtures";
import { EXECUTION_FALLBACK, HANDOFF_TTL_MS, READY_TTL_MS, handoffMatches, readProviderHandoff, safeExecutionReturn } from "../../workspace/src/platform/provider-handoff";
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

test("Provider handoff hints are scoped, expire and never authorize an external return", () => {
  const now = 1_000_000;
  const row = { principalId: "alice", providerOrigin: "https://studio.example/", at: now, href: "/cockpit?v=agent&agent_view=execution&entry=agent.connections" };
  const raw = JSON.stringify(row);
  expect(handoffMatches(raw, "alice", row.providerOrigin, now)).toBe(true);
  expect(handoffMatches(raw, "bob", row.providerOrigin, now)).toBe(false);
  expect(handoffMatches(raw, "alice", "https://other.example/", now)).toBe(false);
  expect(handoffMatches(raw, "alice", row.providerOrigin, now + READY_TTL_MS)).toBe(false);
  expect(readProviderHandoff(raw, now + HANDOFF_TTL_MS, HANDOFF_TTL_MS)).toBeNull();
  expect(readProviderHandoff(raw, now - 1, HANDOFF_TTL_MS)).toBeNull();
  for (const malformed of [null, "broken", "123", "{}", JSON.stringify({ ...row, at: "now" })]) expect(readProviderHandoff(malformed, now, HANDOFF_TTL_MS)).toBeNull();
  expect(safeExecutionReturn(row.href, "https://oc.example")).toBe(row.href);
  for (const unsafe of ["https://evil.example/?v=agent&agent_view=execution", "//evil.example", "/api/oidc", "/?v=map"]) expect(safeExecutionReturn(unsafe, "https://oc.example")).toBe(EXECUTION_FALLBACK);
  expect(canonicalizeRoute(row.href).href).toBe(row.href);
});

test("Provider OIDC resume is recognized only from the explicit callback marker", () => {
  expect(providerOidcResumeUrl("https://oc-next.example/?oidc_resume=1")).toBe("/v1/oidc/resume");
  expect(providerOidcResumeUrl("https://oc-next.example/?oidc_resume=1", "https://oc.example/")).toBe("https://oc.example/v1/oidc/resume");
  expect(providerOidcResumeUrl("https://oc-next.example/?oidc_resume=0")).toBeNull();
  expect(providerOidcResumeUrl("https://oc-next.example/?v=workbench")).toBeNull();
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
  expect(SURFACE_MANIFEST).toHaveLength(24);
  expect(validateSurfaceManifest(SURFACE_MANIFEST)).toEqual([]);
  expect(resolveSurface("/?v=agent&agent_view=execution", { embeddedWorkbench: false }).support).toBe("unavailable");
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
    ["today.attention", "06-daily-loop.html"],
    ["chat.conversation", "10-agent-and-automation.html"],
    ["agent.runtime", "08-interactive-work.html"],
    ["agent.connections", "02-connect-machine.html"],
    ["agent.knowledge", "11-information-and-knowledge.html"],
    ["agent.automation.projects", "09-automatic-work.html"],
    ["agent.automation.schedules", "09-automatic-work.html"],
    ["agent.execution", "08-interactive-work.html"],
    ["space.projects.index", "04-project.html"],
    ["space.project.overview", "04-project.html"],
    ["space.project.intent-extension", "04-project.html"],
    ["space.project.content", "11-information-and-knowledge.html"],
    ["space.project.work", "07-plan-and-track-work.html"],
    ["space.team.roles", "12-team.html"],
    ["space.team.build", "12-team.html"],
    ["space.team.governance", "12-team.html"],
    ["space.team.learning", "12-team.html"],
    ["space.team.object", "12-team.html"],
    ["space.architecture", "12-team.html"],
    ["notebook", "11-information-and-knowledge.html"],
    ["system.connections", "14-owner-administration.html"],
    ["system.integrations", "11-information-and-knowledge.html"],
    ["system.health", "13-recovery.html"],
    ["system.infrastructure", "13-recovery.html"],
  ]);
  const route = canonicalizeRoute("/").snapshot;
  expect(expected.size).toBe(SURFACE_MANIFEST.length);
  for (const surface of SURFACE_MANIFEST) {
    const link = handbookLink(surface.id, route);
    expect(link.href, surface.id).toBe(`/handbook/${expected.get(surface.id)}`);
    expect(link.href, surface.id).not.toMatch(/github\.com|\.md$/);
  }
  expect(handbookLink("agent.automation.projects", canonicalizeRoute("/?v=agent&agent_view=automation").snapshot).href).toBe("/handbook/09-automatic-work.html");
  expect(handbookLink("system.connections", canonicalizeRoute("/?v=onboarding&connection_view=members").snapshot).href).toBe("/handbook/14-owner-administration.html");
});

test("route patches apply the registered history policy", () => {
  expect(canonicalizeRoute("/?today_view=connections").href).toBe("/?v=onboarding&system=integrations");
  expect(resolveSurface("/?v=assistant&assistant=capabilities").surfaceId).toBe("system.integrations");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=machines").href).toBe("/?v=agent&agent_view=connections");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=add").href).toBe("/?v=agent&agent_view=connections");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=programs").href).toBe("/?v=onboarding&connection_view=programs");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=members").href).toBe("/?v=onboarding&connection_view=members");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=invalid").href).toBe("/?v=onboarding&connection_view=programs");
  expect(canonicalizeRoute("/?v=onboarding&connection_view=connected").href).toBe("/?v=onboarding&connection_view=programs");
  expect(canonicalizeRoute("/?v=onboarding&system=health&connection_view=machines").href).toBe("/?v=onboarding&system=health");
  expect(canonicalizeRoute("/?v=onboarding&system=health&health_view=connections").href).toBe("/?v=onboarding&system=health&health_view=connections");
  expect(patchRoute("/?v=agent", { agent_view: "connections" })).toEqual({ href: "/?v=agent&agent_view=connections", history: "replace" });
  expect(patchRoute("/?v=onboarding&connection_view=programs", { connection_view: "members" })).toEqual({ href: "/?v=onboarding&connection_view=members", history: "push" });
  expect(patchRoute("/?v=map&kind=projects", { q: "agent" })).toEqual({
    href: "/?v=map&kind=projects&q=agent",
    history: "replace",
  });
  expect(patchRoute("/?v=map&kind=projects", { obj: "project:one" })).toEqual({
    href: "/?v=map&kind=projects&obj=project%3Aone",
    history: "push",
  });
  expect(canonicalizeRoute("/?v=map&kind=goals&area=learning&q=algorithm&f=active&obj=goal%3Afluency").href).toBe(
    "/?v=map&kind=projects&tag=goal&obj=project%3Afluency&q=algorithm",
  );
  expect(canonicalizeRoute("/?v=workbench&workbench=execution&session=s-1&entry=runtime.live").href).toBe(
    "/?v=agent&agent_view=execution&session=s-1&entry=agent.runtime",
  );
  expect(canonicalizeRoute("/?v=workbench&workbench=execution&session=s-1&entry=runtime.automation").href).toBe(
    "/?v=agent&agent_view=execution&session=s-1&entry=agent.automation",
  );
  expect(canonicalizeRoute("/?v=workbench&workbench=execution&session=s-1&entry=today").href).toBe(
    "/?v=agent&agent_view=execution&session=s-1&entry=today",
  );
  expect(canonicalizeRoute("/?v=workbench&workbench=execution&session=s-1&entry=https://unsafe.example").href).toBe(
    "/?v=agent&agent_view=execution&session=s-1",
  );
});

test("browser controller preserves direct, refresh, Back and Forward restoration", async ({ page }) => {
  test.setTimeout(90_000);
  await mockProbeApi(page);
  await mockM5Api(page);
  await page.route("**/api/space/project/one", (route) => route.fulfill({ status: 404, contentType: "application/json", body: "{}" }));
  await page.goto("/?v=map&kind=projects");
  const moduleUrl = `/@fs/${fileURLToPath(new URL("../../workspace/src/routing/index.ts", import.meta.url)).replaceAll("\\", "/")}`;
  await page.evaluate(async (url) => {
    const { createBrowserRouteController } = await import(url);
    createBrowserRouteController().navigate({ obj: "project:one" });
  }, moduleUrl);
  await expect(page).toHaveURL(/obj=project%3Aone$/);
  await page.reload();
  await expect(page).toHaveURL(/obj=project%3Aone$/);
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
  await page.evaluate(() => window.history.forward());
  await expect(page).toHaveURL(/obj=project%3Aone$/);
});

test("provider boundary accepts only a credential-free independent origin and opaque Session id", () => {
  expect(normalizeProviderOrigin("https://studio.example/", true, "https://oc.example")).toBe("https://studio.example/");
  expect(normalizeProviderOrigin("https://token@studio.example/", true, "https://oc.example")).toBeNull();
  expect(normalizeProviderOrigin("https://oc.example/", true, "https://oc.example")).toBeNull();
  expect(providerSessionId("omnigent-session://session-1")).toBe("session-1");
  expect(providerSessionUrl("https://studio.example/", "session-1")).toBe("https://studio.example/__oc/workbench/c/session-1");
  expect(providerSessionUrl("https://studio.example/", "../escape")).toBe("https://studio.example/");
});

test("machine link uses one focused OC login and reveals a paste-back code", async ({ page }) => {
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

  await page.goto("/link?request=ABCD-EFGH");
  await expect(page.getByRole("heading", { name: "登录并继续" })).toBeVisible();
  await expect(page.getByText("Cockpit Next")).toHaveCount(0);
  await expect(page.getByText("我有一个邀请码")).toHaveCount(0);
  await expect(page.getByText("Google 账号或邮箱")).toBeVisible();
  await expect(page.getByRole("link", { name: "登录并继续" })).toHaveAttribute(
    "href", "/v1/auth/start?return_to=%2Flink%3Frequest%3DABCD-EFGH",
  );
  authed = true;
  await page.goto("/link?request=ABCD-EFGH");
  await expect(page.getByRole("heading", { name: "允许连接这台机器？" })).toBeVisible();
  await expect(page.getByText("Singapore 2")).toBeVisible();
  await expect(page.getByText("Pi", { exact: true })).toBeVisible();
  await expect(page.getByText("项目", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "允许连接" }).click();
  await expect(page.getByRole("heading", { name: "复制一次性验证码" })).toBeVisible();
  await expect(page.getByText("JKLM-NPQR-STUV", { exact: true })).toBeVisible();
});

test("Next CSP and Provider frame-ancestors permit only the declared cross-origin boundary", async () => {
  const nextNginx = await readFile(fileURLToPath(new URL("../../operations/oc-cockpit-next-app.conf", import.meta.url)), "utf8");
  const providerNginx = await readFile(fileURLToPath(new URL("../../../hands/providers/omnigent/operations/omnigent-studio.nginx.conf", import.meta.url)), "utf8");
  const deploy = await readFile(fileURLToPath(new URL("../../deploy-web-next.sh", import.meta.url)), "utf8");
  expect(nextNginx).toContain("frame-src https://studio.enjoyapier.cloud");
  expect(providerNginx).toContain("frame-ancestors 'self' https://mcp.enjoyapier.cloud");
  expect(providerNginx).toContain("return 302 https://mcp.enjoyapier.cloud/cockpit?omnigent_auth=complete");
  expect(providerNginx).toContain("/__oc/workbench/c/");
  expect(providerNginx).toContain('localStorage.setItem("omnigent:background-session-titles","off")');
  expect(providerNginx).toContain('location.replace("/c/"+encodeURIComponent(id))');
  expect(deploy).toContain("OC_NEXT_OMNIGENT_SSO_ENABLED:-1");
  expect(deploy).toContain('VITE_OMNIGENT_SSO_ENABLED=$OMNIGENT_SSO_ENABLED');
});

test("canonical artifacts publish atomically without a Legacy fallback", async () => {
  const deploy = await readFile(fileURLToPath(new URL("../../deploy-web-next.sh", import.meta.url)), "utf8");
  const installer = await readFile(fileURLToPath(new URL("../../operations/install-cockpit-next-nginx.sh", import.meta.url)), "utf8");
  const release = await readFile(fileURLToPath(new URL("../../../tools/release-cockpit.sh", import.meta.url)), "utf8");
  expect(deploy).toContain("OC_NEXT_ACTIVATE:-1");
  expect(deploy).toContain("https://oc.enjoyapier.cloud");
  expect(deploy).toContain('mv -Tf "$DST/current.next" "$DST/current"');
  expect(deploy).not.toContain("VITE_LEGACY_ORIGIN");
  expect(deploy).not.toContain("oc-legacy.enjoyapier.cloud");
  expect(installer).toContain("OC_RELEASE_NGINX_SOURCE");
  expect(release).toContain(".release-host");
  expect(release).toContain("OC_RELEASE_NGINX_SOURCE=");
});

test("mobile Web app is installable and never caches Authority API responses", async () => {
  const root = new URL("../", import.meta.url);
  const manifest = JSON.parse(await readFile(new URL("public/manifest.webmanifest", root), "utf8")) as { name: string; display: string; start_url: string; icons: Array<{ sizes: string }> };
  const worker = await readFile(new URL("public/sw.js", root), "utf8");
  const html = await readFile(new URL("index.html", root), "utf8");
  expect(manifest.display).toBe("standalone");
  expect(manifest.name).toBe("ContextOctopus Workspace");
  expect(manifest.start_url).toBe("/m");
  expect(manifest.icons.map((icon) => icon.sizes)).toEqual(["192x192", "512x512"]);
  expect(worker).toContain('url.pathname.startsWith("/v1/")');
  expect(worker).toContain('url.pathname === "/privacy.html"');
  expect(worker).toContain('url.pathname.startsWith("/contextoctopus/")');
  expect(worker).toContain('"kind"');
  expect(worker).toContain('"project"');
  expect(worker).toContain('"runtime_resource"');
  expect(worker).toContain("APP_ROOT_QUERY_KEYS.has(key)");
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
