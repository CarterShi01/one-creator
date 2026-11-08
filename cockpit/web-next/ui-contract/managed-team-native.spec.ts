import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { parseManagedTeamTree } from "../../contract/team-tree";
import { buildTeamGraph } from "../../workspace/src/surfaces/operations/team-graph";
import { mockHomeApi, mockM5Api, mockM8OperationsApi, mockProbeApi } from "./fixtures";

test("actual native accepted HTTP and BFF wires project and render the released generation", async ({ page }) => {
  const directory = process.env.OC_TEAM_TREE_WIRE_EVIDENCE_DIR;
  expect(directory, "Parent native wire directory is mandatory; synthetic replacement is forbidden").toBeTruthy();
  const load = async (name: string) => parseManagedTeamTree(JSON.parse(await readFile(join(directory!, `${name}.json`), "utf8")));
  const [before, retained, after, bff] = await Promise.all(["before", "retained", "after", "actual-bff"].map(load));
  expect(retained!.view.generation_uuid).toBe(before!.view.generation_uuid);
  expect(after!.view.generation_uuid).not.toBe(before!.view.generation_uuid);
  expect(bff!.source).toBe("accepted-graph");
  const model = buildTeamGraph(after!)!;
  const role = model.nodes.find((node) => node.portalRole?.name === "worker")!;
  expect(role.label).toBe("renamed");
  expect(role.members.filter((member) => member.kind === "skill").map((member) => member.name)).toEqual(["procedure", "extra"]);
  expect(role.members.flatMap((member) => member.refs).every((ref) => ref.includes(after!.view.generation_uuid))).toBe(true);
  await mockProbeApi(page);
  await mockHomeApi(page);
  await mockM5Api(page);
  await mockM8OperationsApi(page);
  await page.route("**/v1/me", (route) => route.fulfill({
    json: { login_required: true, authed: true, user: after!.view.actor_id,
      principal: { kind: "account", id: after!.view.actor_id, permissions: ["*"], permission_revision: 1, access_revision: 1 } },
  }));
  await page.route("**/v1/team/tree", (route) => route.fulfill({ json: after }));
  await page.goto("/cockpit?v=map&kind=team");
  await expect(page.getByRole("treeitem", { name: /renamed/ })).toBeVisible();
  await page.getByRole("treeitem", { name: /renamed/ }).click();
  await expect(page.getByText("Node · profile-id · Revision · 2")).toBeVisible();
  await page.getByRole("link", { name: "Skills 2" }).click();
  await page.getByRole("button", { name: /skill.*extra/ }).click();
  await expect(page.getByRole("heading", { name: "extra", exact: true })).toBeVisible();
});
