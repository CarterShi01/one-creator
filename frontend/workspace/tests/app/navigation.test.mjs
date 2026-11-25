import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { canonicalizeRoute, resolveSurface, SURFACE_MANIFEST } from "@frontend/frontend-core";
import {
  activeDomain, activeNavigationLeaf, activeNavigationPath, breadcrumbFor, navigationBranches, navigationBranchesFor, navigationNodeIsCurrent,
} from "../../src/app/navigation/navigation.model.ts";
import { handbookLink } from "../../src/app/handbook.ts";

const fixtures = JSON.parse(readFileSync(new URL("../../../web/migration/route-fixtures.json", import.meta.url), "utf8")).fixtures;

test("every frozen route fixture, including each retired alias, canonicalizes to the current views", () => {
  for (const fixture of fixtures) {
    assert.equal(canonicalizeRoute(fixture.input).href, fixture.canonical, fixture.id);
    assert.equal(resolveSurface(fixture.input).surfaceId, fixture.surface, fixture.id);
    // Canonical routes are fixed points and never resurrect a retired view.
    assert.equal(canonicalizeRoute(fixture.canonical).href, fixture.canonical, `${fixture.id} is stable`);
    assert.doesNotMatch(fixture.canonical, /[?&](v=map|v=chat|kind=|ptab=work)/, fixture.id);
  }
});

test("retired link forms land on 项目 / 团队 / 工作 / Agent / 系统", () => {
  const cases = [
    ["/?v=map&kind=projects", "/?v=projects"],
    ["/?v=map&kind=projects&obj=project%3Ademo&ptab=content", "/?v=projects&obj=project%3Ademo"],
    ["/?v=map&kind=projects&obj=project%3Ademo&ptab=work", "/?v=work&project=demo"],
    ["/?v=map&kind=projects&obj=project%3Ademo&ptab=work&work_view=dag&task=9&sel=10", "/?v=work&work_view=dag&project=demo&task=9&sel=10"],
    ["/?v=map&kind=tasks&task_view=dag&task=9", "/?v=work&work_view=dag&task=9"],
    ["/?v=map&kind=team&team_area=governance", "/?v=team"],
    ["/?v=map&kind=architecture", "/?v=system&system=architecture"],
    ["/?v=onboarding&system=map", "/?v=system&system=architecture"],
    // 系统 moved from `v=onboarding` to `v=system`; it is now 主机 (概览 · 文件 · 成员 · 运行状态) with no 设置 layer.
    ["/?v=onboarding&connection_view=members", "/?v=system&system=members"],
    ["/?v=onboarding&connection_view=update", "/?v=system"],
    ["/?v=onboarding&connection_view=address", "/?v=system&settings_view=address"],
    ["/?v=system&system=settings", "/?v=system"],
    ["/?v=system&system=settings&settings_view=members", "/?v=system&system=members"],
    ["/?v=system&system=settings&settings_view=update", "/?v=system"],
    // 外观 belongs to this application's settings.
    ["/?v=system&system=settings&settings_view=appearance", "/?v=settings&settings_view=appearance"],
    ["/?v=system&system=settings&settings_view=colours", "/?v=system"],
    ["/?v=onboarding&system=health&health_view=storage", "/?v=system&system=health&health_view=storage"],
    ["/?v=onboarding&system=files&path=team", "/?v=system&system=files&path=team"],
    ["/?v=system", "/?v=system"],
    ["/?v=system&system=overview", "/?v=system"],
    ["/?v=system&settings_view=update", "/?v=system"],
    // 应用设置 and 连接: pages of this application.
    ["/cockpit?v=settings&settings_view=bogus", "/cockpit?v=settings"],
    ["/cockpit?v=settings&settings_view=diagnostics", "/cockpit?v=settings&settings_view=diagnostics"],
    ["/cockpit?v=connection&system=files", "/cockpit?v=connection"],
    // The 外部 Agent page was removed; its links and the retired chat forms land on Agent.
    ["/?v=chat&provider_target=project%3A%2F%2Fdemo", "/?v=agent"],
    ["/?v=agent&agent_view=providers&provider_target=project%3A%2F%2Fdemo", "/?v=agent"],
    ["/cockpit?v=map&kind=projects", "/cockpit?v=projects"],
    // 项目 is the home: an address without a view opens it.
    ["/cockpit", "/cockpit"],
    ["/cockpit?v=home", "/cockpit"],
    ["/cockpit?v=does-not-exist&obj=project%3Ademo", "/cockpit"],
    // The 消息 home, running work, machines and schedules moved under 自动化.
    ["/cockpit?msg=msg_0123456789abcdef01234567", "/cockpit?v=automation&automation_view=messages&msg=msg_0123456789abcdef01234567"],
    ["/cockpit?today_view=updates", "/cockpit?v=automation&automation_view=messages"],
    ["/cockpit?today_view=external", "/cockpit?v=automation&automation_view=messages"],
    ["/cockpit?today_view=direction", "/cockpit?v=automation"],
    ["/?v=agent&agent_view=dispatch", "/?v=automation&automation_view=running"],
    ["/?v=agent&agent_view=runtime", "/?v=automation&automation_view=running"],
    ["/?v=agent&agent_view=automation&job=resident-automation%3A%2F%2Fa%2Fb", "/?v=automation&automation_view=schedules&job=resident-automation%3A%2F%2Fa%2Fb"],
    ["/?v=work&work_view=dispatch&project=demo", "/?v=automation&automation_view=running&project=demo"],
    ["/?v=cron", "/?v=automation&automation_view=schedules"],
    ["/?v=agent&agent_view=connections", "/?v=agent"],
    ["/?v=automation&automation_view=router", "/?v=automation"],
    ["/?v=automation&automation_view=messages&f=you&tag=waiting", "/?v=automation&automation_view=messages&tag=waiting"],
  ];
  for (const [input, expected] of cases) assert.equal(canonicalizeRoute(input).href, expected, input);
  assert.equal(canonicalizeRoute("/cockpit?v=agent&machine=machine%3A%2F%2Fbuild-01").href,
    "/cockpit?v=agent&machine=machine%3A%2F%2Fbuild-01");
  assert.equal(canonicalizeRoute("/cockpit?v=agent&agent=connection-a&session=rrun_0123456789abcdef0123456789abcdef").href,
    "/cockpit?v=agent&agent=connection-a&session=rrun_0123456789abcdef0123456789abcdef");
  assert.equal(canonicalizeRoute("/cockpit?v=agent&session=rrun_0123456789abcdef0123456789abcdef").href,
    "/cockpit?v=agent");
  assert.equal(resolveSurface("/cockpit?v=agent&agent=connection-a&session=rrun_0123456789abcdef0123456789abcdef").detail?.kind,
    "session");
  // `system=files` is the Files page now, not an alias for project memory.
  assert.equal(resolveSurface("/?v=system&system=files&path=team").surfaceId, "system.files");
  assert.equal(resolveSurface("/?v=onboarding&connection_view=address").surfaceId, "system.overview");
  assert.equal(resolveSurface("/?v=system").surfaceId, "system.overview");
  assert.equal(resolveSurface("/?v=system&system=members").surfaceId, "system.members");
  assert.equal(resolveSurface("/cockpit?v=settings").surfaceId, "app.settings");
  assert.equal(resolveSurface("/cockpit?v=connection").surfaceId, "app.connection");
});

test("navigation reads Agent · 项目 · 团队 · 工作 · 自动化 · 主机 with the agreed sub-items", () => {
  // Agent and 工作 list only their top level: their views are tabs on the page.
  assert.deepEqual(navigationBranches.map((branch) => branch.label), ["Agent", "项目", "团队", "工作", "自动化", "主机"]);
  const children = Object.fromEntries(navigationBranches.map((branch) => [branch.id, branch.children.map((node) => node.label)]));
  assert.deepEqual(children.agent, []);
  assert.deepEqual(children.projects, []);
  assert.deepEqual(children.team, []);
  assert.deepEqual(children.work, []);
  assert.deepEqual(children.automation, ["中控", "消息", "执行", "定时"]);
  // The modules whose waiting items and unseen changes show beside their entry.
  assert.deepEqual(navigationBranches.filter((branch) => branch.attention).map((branch) => [branch.id, branch.attention]),
    [["projects", "project"], ["team", "team"], ["work", "work"], ["automation", "automation"], ["system", "system"]]);
  // 主机 has no 设置 layer: the one 设置 in the window is this application's (bottom left).
  assert.deepEqual(children.system, ["概览", "文件", "成员", "运行状态"]);
  assert.equal(navigationBranches.flatMap((branch) => [branch, ...branch.children]).some((node) => node.label.includes("设置")), false);
  for (const node of navigationBranches) assert.equal("component" in node, false, node.id);
  for (const branch of navigationBranches) {
    for (const node of [branch, ...branch.children]) {
      assert.equal(canonicalizeRoute(node.href).href, node.href, `${node.id} links to a canonical route`);
      assert.ok(SURFACE_MANIFEST.some((surface) => surface.id === resolveSurface(node.href).surfaceId), node.id);
    }
  }
});

test("active domain, current leaf and component follow the new surfaces", () => {
  const domain = (href) => activeDomain(canonicalizeRoute(href).snapshot);
  assert.equal(domain("/cockpit"), "projects");
  assert.equal(domain("/cockpit?v=automation&automation_view=messages"), "automation");
  assert.equal(domain("/cockpit?msg=msg_0123456789abcdef01234567"), "automation");
  assert.equal(domain("/cockpit?v=agent&agent_view=connect"), "agent");
  assert.equal(domain("/cockpit?v=projects&obj=project%3Ademo"), "projects");
  assert.equal(domain("/cockpit?v=team&obj=role%3Apm"), "team");
  assert.equal(domain("/cockpit?v=work&work_view=dispatch"), "automation");
  assert.equal(domain("/cockpit?v=work&work_view=dag"), "work");
  assert.equal(domain("/cockpit?v=onboarding&system=files"), "system");
  assert.equal(domain("/cockpit?v=system&system=settings"), "system");
  // 应用设置 and 连接 belong to no sidebar module.
  assert.equal(domain("/cockpit?v=settings"), null);
  assert.equal(domain("/cockpit?v=connection"), null);
  assert.deepEqual(breadcrumbFor(navigationBranches, null, "app.settings").map((node) => node.label), ["应用设置"]);
  assert.deepEqual(breadcrumbFor(navigationBranches, null, "app.connection").map((node) => node.label), ["连接"]);
  assert.deepEqual(breadcrumbFor(navigationBranches, "system", "system.architecture").map((node) => node.label), ["主机", "运行状态"]);
  assert.equal(domain("/cockpit?v=map&kind=architecture"), "system");
  const work = navigationBranches.find((branch) => branch.id === "work");
  assert.equal(navigationNodeIsCurrent(work, "work.dag"), true);
  const agent = navigationBranches.find((branch) => branch.id === "agent");
  assert.equal(navigationNodeIsCurrent(agent, "agent.connect"), true);
  const system = navigationBranches.find((branch) => branch.id === "system");
  assert.equal(activeNavigationLeaf(system, "system.architecture")?.id, "system-status");
  assert.equal(activeNavigationLeaf(system, "system.health")?.id, "system-status");
  assert.equal(activeNavigationLeaf(system, "system.overview")?.id, "system-overview");
  assert.equal(activeNavigationLeaf(system, "system.members")?.id, "system-members");
  assert.equal(activeNavigationLeaf(system, "system.files")?.id, "system-files");
  const team = navigationBranches.find((branch) => branch.id === "team");
  assert.equal(navigationNodeIsCurrent(team, "team.object"), true);
  const automation = navigationBranches.find((branch) => branch.id === "automation");
  assert.deepEqual(activeNavigationPath(automation, "automation.running").map((node) => node.id), ["automation-running"]);
  assert.deepEqual(activeNavigationPath(automation, "automation.router").map((node) => node.id), ["automation-router"]);
});

test("platforms narrow the branches without losing a landing page", () => {
  assert.deepEqual(navigationBranchesFor().map((branch) => branch.id), ["agent", "projects", "team", "work", "automation", "system"]);
  const mobile = navigationBranchesFor("mobile");
  assert.deepEqual(mobile.map((branch) => branch.id), ["work", "automation", "system"]);
  assert.deepEqual(mobile.find((branch) => branch.id === "automation").children.map((node) => node.id), ["automation-messages", "automation-running"]);
  assert.equal(mobile.find((branch) => branch.id === "automation").href, "/cockpit?v=automation&automation_view=messages");
  assert.deepEqual(mobile.find((branch) => branch.id === "system").children.map((node) => node.id), ["system-files"]);
  assert.equal(mobile.find((branch) => branch.id === "system").href, "/cockpit?v=system&system=files");
});

test("every surface has a same-origin handbook chapter", () => {
  const route = canonicalizeRoute("/").snapshot;
  for (const surface of SURFACE_MANIFEST) assert.match(handbookLink(surface.id, route).href, /^\/handbook\/\d\d-[a-z-]+\.html$/, surface.id);
});

test("handbook help distinguishes observation, execution, files and direction journeys", () => {
  const cases = [
    ["/cockpit?v=automation", "06-daily-loop.html"],
    ["/cockpit?v=automation&automation_view=messages", "06-daily-loop.html"],
    ["/cockpit?v=automation&automation_view=running", "09-automatic-work.html"],
    ["/cockpit?v=automation&automation_view=schedules", "10-agent-and-automation.html"],
    ["/cockpit?v=agent", "02-connect-machine.html"],
    ["/cockpit?v=projects&obj=project%3Ademo&extension=intent", "04-project.html"],
    ["/cockpit?v=onboarding&system=integrations", "13-recovery.html"],
    ["/cockpit?v=system&system=files", "11-information-and-knowledge.html"],
    ["/cockpit?v=system&system=architecture", "12-team.html"],
    ["/cockpit?v=work&work_view=automation&project=demo", "04-project.html"],
    ["/cockpit?v=system", "14-owner-administration.html"],
    ["/cockpit?v=system&system=members", "14-owner-administration.html"],
    ["/cockpit?v=settings", "13-recovery.html"],
    ["/cockpit?v=connection", "02-connect-machine.html"],
  ];
  for (const [href, file] of cases) {
    const surface = resolveSurface(href);
    assert.equal(handbookLink(surface.surfaceId, surface.route).href, `/handbook/${file}`, href);
  }
});
