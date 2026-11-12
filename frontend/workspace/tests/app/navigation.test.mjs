import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { canonicalizeRoute, resolveSurface, SURFACE_MANIFEST } from "@frontend/frontend-core";
import {
  activeDomain, activeNavigationPath, componentForSurface, navigationBranches, navigationBranchesFor, navigationNodeIsCurrent,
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
    ["/?v=map&kind=projects&obj=project%3Ademo&ptab=content", "/?v=projects&obj=project%3Ademo&ptab=content"],
    ["/?v=map&kind=projects&obj=project%3Ademo&ptab=work", "/?v=work&project=demo"],
    ["/?v=map&kind=projects&obj=project%3Ademo&ptab=work&work_view=dag&task=9&sel=10", "/?v=work&work_view=dag&project=demo&task=9&sel=10"],
    ["/?v=map&kind=tasks&task_view=dag&task=9", "/?v=work&work_view=dag&task=9"],
    ["/?v=map&kind=team&team_area=governance", "/?v=team&team_area=governance"],
    ["/?v=map&kind=architecture", "/?v=onboarding&system=architecture"],
    ["/?v=onboarding&system=map", "/?v=onboarding&system=architecture"],
    ["/?v=chat&provider_target=project%3A%2F%2Fdemo", "/?v=agent&agent_view=providers&provider_target=project%3A%2F%2Fdemo"],
    ["/?v=agent&agent_view=dispatch", "/?v=work&work_view=dispatch"],
    ["/?v=agent&agent_view=autopilot", "/?v=agent&agent_view=autopilot"],
    ["/cockpit?v=map&kind=projects", "/cockpit?v=projects"],
  ];
  for (const [input, expected] of cases) assert.equal(canonicalizeRoute(input).href, expected, input);
  // `system=files` is the Files page now, not an alias for project memory.
  assert.equal(resolveSurface("/?v=onboarding&system=files&path=team").surfaceId, "system.files");
});

test("navigation reads 消息 · Agent · 项目 · 团队 · 工作 · 系统 with the agreed sub-items", () => {
  assert.deepEqual(navigationBranches.map((branch) => branch.label), ["消息", "Agent", "项目", "团队", "工作", "系统"]);
  const children = Object.fromEntries(navigationBranches.map((branch) => [branch.id, branch.children.map((node) => node.label)]));
  assert.deepEqual(children.agent, ["运行", "Agent 与连接", "外部 Agent", "自动驾驶", "知识同步", "自动化"]);
  assert.deepEqual(children.projects, []);
  assert.deepEqual(children.team, ["角色与能力", "能力建设", "治理", "能力优化"]);
  assert.deepEqual(children.work, ["看板", "依赖图", "任务派发"]);
  assert.deepEqual(children.system, ["接入与权限", "信息集成", "健康", "基础设施", "文件", "架构"]);
  for (const branch of navigationBranches) {
    for (const node of [branch, ...branch.children]) {
      assert.equal(canonicalizeRoute(node.href).href, node.href, `${node.id} links to a canonical route`);
      assert.ok(SURFACE_MANIFEST.some((surface) => surface.id === resolveSurface(node.href).surfaceId), node.id);
    }
  }
});

test("active domain, current leaf and component follow the new surfaces", () => {
  const domain = (href) => activeDomain(canonicalizeRoute(href).snapshot);
  assert.equal(domain("/cockpit"), "today");
  assert.equal(domain("/cockpit?v=agent&agent_view=providers"), "agent");
  assert.equal(domain("/cockpit?v=projects&obj=project%3Ademo"), "projects");
  assert.equal(domain("/cockpit?v=team&obj=role%3Apm"), "team");
  assert.equal(domain("/cockpit?v=work&work_view=dispatch"), "work");
  assert.equal(domain("/cockpit?v=onboarding&system=files"), "system");
  assert.equal(domain("/cockpit?v=map&kind=architecture"), "system");
  const work = navigationBranches.find((branch) => branch.id === "work");
  assert.deepEqual(activeNavigationPath(work, "work.dag").map((node) => node.id), ["work-dag"]);
  assert.deepEqual(activeNavigationPath(work, "work.automation").map((node) => node.id), ["work-board"]);
  const team = navigationBranches.find((branch) => branch.id === "team");
  assert.equal(navigationNodeIsCurrent(team.children[0], "team.object"), true);
  assert.equal(componentForSurface("work.board"), "work");
  assert.equal(componentForSurface("projects.content"), "projects");
  assert.equal(componentForSurface("team.governance"), "expert_teams");
  assert.equal(componentForSurface("system.architecture"), "projects");
  assert.equal(componentForSurface("system.files"), "core");
});

test("components and platforms narrow the branches without losing a landing page", () => {
  const all = new Set(["core", "projects", "work", "expert_teams"]);
  assert.deepEqual(navigationBranchesFor(new Set(["core"])).map((branch) => branch.id), ["system"]);
  assert.deepEqual(navigationBranchesFor(all).map((branch) => branch.id), ["today", "agent", "projects", "team", "work", "system"]);
  const mobile = navigationBranchesFor(all, "mobile");
  assert.deepEqual(mobile.map((branch) => branch.id), ["today", "agent", "work", "system"]);
  assert.deepEqual(mobile.find((branch) => branch.id === "system").children.map((node) => node.id), ["files"]);
  assert.equal(mobile.find((branch) => branch.id === "system").href, "/cockpit?v=onboarding&system=files");
});

test("every surface has a same-origin handbook chapter", () => {
  const route = canonicalizeRoute("/").snapshot;
  for (const surface of SURFACE_MANIFEST) assert.match(handbookLink(surface.id, route).href, /^\/handbook\/\d\d-[a-z-]+\.html$/, surface.id);
});

test("handbook help distinguishes observation, execution, files and direction journeys", () => {
  const cases = [
    ["/cockpit?today_view=direction", "03-direction.html"],
    ["/cockpit?v=projects&obj=project%3Ademo&extension=intent", "03-direction.html"],
    ["/cockpit?v=projects&obj=project%3Ademo&ptab=content", "11-information-and-knowledge.html"],
    ["/cockpit?v=agent&agent_view=autopilot", "02-connect-machine.html"],
    ["/cockpit?v=agent&agent_view=automation", "10-agent-and-automation.html"],
    ["/cockpit?v=agent&agent_view=providers", "10-agent-and-automation.html"],
    ["/cockpit?v=onboarding&system=integrations", "10-agent-and-automation.html"],
    ["/cockpit?v=onboarding&system=files", "11-information-and-knowledge.html"],
    ["/cockpit?v=work&work_view=dispatch", "09-automatic-work.html"],
    ["/cockpit?v=work&work_view=automation&project=demo", "09-automatic-work.html"],
    ["/cockpit?v=onboarding&connection_view=members", "14-owner-administration.html"],
  ];
  for (const [href, file] of cases) {
    const surface = resolveSurface(href);
    assert.equal(handbookLink(surface.surfaceId, surface.route).href, `/handbook/${file}`, href);
  }
});
