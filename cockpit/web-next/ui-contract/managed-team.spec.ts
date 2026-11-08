import { expect, test } from "@playwright/test";
import { managedTeamTreeFixture } from "../../contract/fixtures/managed-team-tree.mjs";
import { mockHomeApi, mockM5Api, mockM8OperationsApi, mockProbeApi } from "./fixtures";

async function actorProbe(page: import("@playwright/test").Page) {
  await page.route("**/api/me", (route) => route.fulfill({
    json: { login_required: true, authed: true, user: "actor",
      principal: { kind: "account", id: "actor", permissions: ["*"], permission_revision: 1, access_revision: 1 } },
  }));
}

test("accepted Team shows renamed Role, stable Profile, new Skill and exact returned ref", async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await actorProbe(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  const tree = managedTeamTreeFixture(true);
  let staticReads = 0;
  await page.route("**/api/system/role-map", (route) => { staticReads += 1; return route.abort(); });
  await page.route("**/api/team/tree", (route) => route.fulfill({ json: tree }));
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("tree", { name: "Team Role 目录" })).toBeVisible();
  await expect(page.getByText("Accepted Graph · 当前授权 metadata · 只读候选接线")).toBeVisible();
  await page.getByRole("treeitem", { name: /renamed/ }).click();
  await expect(page).toHaveURL(/team_node=role%3Aoc.runtime.team-fixture%3Aprofile-id/);
  await expect(page.getByRole("article", { name: "renamed Role 概况" })).toContainText("Profile · worker");
  await expect(page.getByText("Node · profile-id · Revision · 2")).toBeVisible();
  await page.getByRole("link", { name: "Skills 2" }).click();
  await page.getByRole("button", { name: /skill.*extra/ }).click();
  await expect(page.getByRole("heading", { name: "extra", exact: true })).toBeVisible();
  await expect(page.getByText("当前目录仅披露 metadata，未签收流程正文；不会回退静态说明。")).toBeVisible();
  await expect(page).toHaveURL(/team_item=ctxg/);
  expect(staticReads).toBe(0);
});

test("managed partial payload is unavailable, and fresh reads replace old generation", async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await actorProbe(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  let second = false;
  let rejected = false;
  let reads = 0;
  await page.route("**/api/team/tree", (route) => {
    reads += 1;
    const value = managedTeamTreeFixture(second);
    return route.fulfill({ json: rejected ? { ...value, roster: [] } : value });
  });
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("treeitem", { name: /worker/ })).toBeVisible();
  second = true;
  await page.reload();
  await expect(page.getByRole("treeitem", { name: /renamed/ })).toBeVisible();
  expect(reads).toBeGreaterThanOrEqual(2);
  rejected = true;
  await page.reload();
  await expect(page.getByRole("heading", { name: "Team Role 目录不可达" })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /renamed/ })).toHaveCount(0);
});

test("in-document actor and permission transition clears old managed Team query", async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  let changed = false;
  let reads = 0;
  await page.route("**/api/me", (route) => route.fulfill({
    json: { login_required: true, authed: true, user: changed ? "other" : "actor",
      principal: { kind: "account", id: changed ? "other" : "actor", permissions: ["*"],
        permission_revision: changed ? 2 : 1, access_revision: changed ? 2 : 1 } },
  }));
  await page.route("**/api/team/tree", (route) => {
    reads += 1;
    return route.fulfill(changed ? { status: 403, json: { error: "forbidden" } } : { json: managedTeamTreeFixture() });
  });
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("treeitem", { name: /worker/ })).toBeVisible();
  changed = true;
  await page.evaluate(() => window.dispatchEvent(new Event("cockpit-platform-resume")));
  await expect(page.getByRole("treeitem", { name: /worker/ })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Team Role 目录不可达" })).toBeVisible();
  expect(reads).toBeGreaterThanOrEqual(2);
});

test("wrong actor and old generation refs are refused instead of name-retargeted", async ({ page }) => {
  await mockProbeApi(page);
  await mockHomeApi(page);
  await actorProbe(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  let valid = false;
  await page.route("**/api/team/tree", (route) => {
    const tree = managedTeamTreeFixture(true);
    return route.fulfill({ json: valid ? tree : { ...tree, view: { ...tree.view, actor_id: "other" } } });
  });
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("heading", { name: "Team Role 目录不可达" })).toBeVisible();
  await expect(page.getByRole("treeitem", { name: /renamed/ })).toHaveCount(0);
  valid = true;
  const oldRef = managedTeamTreeFixture().catalog.nodes[2]!.ref;
  await page.goto(`/cockpit?v=map&kind=team&team_view=skills&team_item=${encodeURIComponent(oldRef)}`);
  await expect(page.getByRole("heading", { name: "所选引用不属于当前授权 generation" })).toBeVisible();
  await page.getByRole("button", { name: "读取当前授权目录" }).click();
  await expect(page.getByRole("treeitem", { name: /renamed/ })).toBeVisible();
});
