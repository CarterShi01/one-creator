import { expect, test } from "@playwright/test";
import { managedTeamTreeFixture } from "../../contract/fixtures/managed-team-tree.mjs";
import { mockM5Api, mockM8OperationsApi, mockProbeApi, teamRosterFromTree } from "./fixtures";

async function actorProbe(page: import("@playwright/test").Page) {
  await page.route("**/v1/me", (route) => route.fulfill({
    json: { login_required: true, authed: true, user: "actor",
      principal: { kind: "account", id: "actor", permissions: ["*"], permission_revision: 1, access_revision: 1 } },
  }));
}

test("accepted Team shows renamed Role, stable Profile, new Skill and exact returned ref", async ({ page }) => {
  await mockProbeApi(page);
  await actorProbe(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  const tree = managedTeamTreeFixture(true);
  let staticReads = 0;
  await page.route("**/v1/system/role-map", (route) => { staticReads += 1; return route.abort(); });
  await page.route("**/v1/team/tree", (route) => route.fulfill({ json: tree }));
  // The collection reads the roster the server projects from that tree (round two).
  await page.route("**/v1/team/roster", (route) => route.fulfill({ json: teamRosterFromTree(tree) }));
  await page.goto("/cockpit?v=team");
  await page.locator("[data-member-row]").filter({ hasText: /renamed/ }).click();
  // A renamed Role keeps its profile name as the member's stable key.
  await expect(page).toHaveURL(/obj=role%3Aworker/);
  await expect(page.getByRole("heading", { level: 1, name: "renamed" })).toBeVisible();
  await expect(page.getByText("成员 worker", { exact: true })).toBeVisible();
  await expect(page.locator(".oc-team-facts")).toContainText("修订 2");
  await expect(page.locator(".oc-team-capability", { hasText: "extra" })).toHaveCount(1);
  expect(staticReads).toBe(0);
});

test("an unavailable roster is said, and fresh reads replace old generation", async ({ page }) => {
  await mockProbeApi(page);
  await actorProbe(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  let second = false;
  let rejected = false;
  let reads = 0;
  await page.route("**/v1/team/roster", (route) => {
    reads += 1;
    return route.fulfill(rejected ? { status: 503, json: { error: "team_unavailable" } }
      : { json: teamRosterFromTree(managedTeamTreeFixture(second)) });
  });
  await page.goto("/cockpit?v=team");
  await expect(page.locator("[data-member-row]").filter({ hasText: /worker/ })).toBeVisible();
  second = true;
  await page.reload();
  await expect(page.locator("[data-member-row]").filter({ hasText: /renamed/ })).toBeVisible();
  expect(reads).toBeGreaterThanOrEqual(2);
  rejected = true;
  await page.reload();
  await expect(page.getByRole("heading", { name: "团队目录暂时读不到" })).toBeVisible();
  await expect(page.locator("[data-member-row]").filter({ hasText: /renamed/ })).toHaveCount(0);
});

test("in-document actor and permission transition clears old managed Team query", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  let changed = false;
  let reads = 0;
  await page.route("**/v1/me", (route) => route.fulfill({
    json: { login_required: true, authed: true, user: changed ? "other" : "actor",
      principal: { kind: "account", id: changed ? "other" : "actor", permissions: ["*"],
        permission_revision: changed ? 2 : 1, access_revision: changed ? 2 : 1 } },
  }));
  await page.route("**/v1/team/roster", (route) => {
    reads += 1;
    return route.fulfill(changed ? { status: 403, json: { error: "forbidden" } } : { json: teamRosterFromTree(managedTeamTreeFixture()) });
  });
  await page.goto("/cockpit?v=team");
  await expect(page.locator("[data-member-row]").filter({ hasText: /worker/ })).toBeVisible();
  changed = true;
  await page.evaluate(() => window.dispatchEvent(new Event("cockpit-platform-resume")));
  await expect(page.locator("[data-member-row]").filter({ hasText: /worker/ })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "团队目录暂时读不到" })).toBeVisible();
  expect(reads).toBeGreaterThanOrEqual(2);
});

test("a member's tree for another actor is refused, and old generation refs are not addresses", async ({ page }) => {
  await mockProbeApi(page);
  await actorProbe(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  let valid = false;
  await page.route("**/v1/team/tree", (route) => {
    const tree = managedTeamTreeFixture(true);
    return route.fulfill({ json: valid ? tree : { ...tree, view: { ...tree.view, actor_id: "other" } } });
  });
  await page.route("**/v1/team/roster", (route) => route.fulfill({ json: teamRosterFromTree(managedTeamTreeFixture(true)) }));
  // The opened member reads the tree; another actor's tree lends it no capabilities.
  await page.goto("/cockpit?v=team&obj=role%3Aworker");
  await expect(page.getByRole("heading", { level: 1, name: "renamed" })).toBeVisible();
  await expect(page.locator(".oc-team-capability")).toHaveCount(0);
  valid = true;
  // Old Skill/Tool refs are no longer addresses; the page reads the current authorized tree.
  const oldRef = managedTeamTreeFixture().catalog.nodes[2]!.ref;
  await page.goto(`/cockpit?v=team&team_view=skills&team_item=${encodeURIComponent(oldRef)}`);
  await expect(page).toHaveURL(/\?v=team$/);
  await page.locator("[data-member-row]").filter({ hasText: /renamed/ }).click();
  await expect(page.locator(".oc-team-capability", { hasText: "extra" })).toHaveCount(1);
});
