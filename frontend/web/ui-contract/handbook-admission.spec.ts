import { expect, test } from "@playwright/test";

function anonymous() {
  return { login_required: true, authed: false, user: null, principal: null };
}

function admitted(id: string, permissions: readonly string[] = []) {
  return {
    login_required: true, authed: true, user: id,
    principal: { kind: "account", id, permissions, permission_revision: 1 },
  };
}

test("the global handbook entry follows the current product surface", async ({ page }) => {
  await page.route("**/v1/me", (route) => route.fulfill({ json: admitted("founder", ["account.manage"]) }));
  // The handbook entry lives in the Account menu ("帮助与文档") since the unified identity chrome.
  await page.goto("/");
  await page.getByRole("button", { name: /账户菜单/ }).click();
  await expect(page.getByRole("link", { name: "帮助与文档" })).toHaveAttribute("href", "/handbook/04-project.html");

  await page.goto("/?v=onboarding&connection_view=members");
  await page.getByRole("button", { name: /账户菜单/ }).click();
  await expect(page.getByRole("link", { name: "帮助与文档" })).toHaveAttribute("href", "/handbook/14-owner-administration.html");

  for (const [route, chapter] of [
    ["/?v=onboarding&system=files", "11-information-and-knowledge"],
    ["/?v=automation&automation_view=schedules", "10-agent-and-automation"],
    ["/?v=automation&automation_view=running", "09-automatic-work"],
    ["/?v=automation", "06-daily-loop"],
  ]) {
    await page.goto(route);
    await page.getByRole("button", { name: /账户菜单/ }).click();
    await expect(page.getByRole("link", { name: "帮助与文档" })).toHaveAttribute("href", `/handbook/${chapter}.html`);
  }
});

test("admission delegates authentication and recovery to WorkOS", async ({ page }) => {
  await page.route("**/v1/me", (route) => route.fulfill({ json: anonymous() }));
  await page.route("**/v1/auth/start?*", async (route) => {
    const target = new URL(route.request().url());
    expect(target.searchParams.get("return_to")).toBe("/?v=projects");
    await route.fulfill({ status: 302, headers: {
      location: "/?v=projects&auth_error=identity_not_linked",
    } });
  });
  await page.goto("/?v=projects");
  await expect(page.getByRole("alert")).toContainText("此邮箱尚未获准");
  await expect(page.getByRole("link", { name: "继续登录" })).toHaveAttribute(
    "href", "/v1/auth/start?return_to=%2F%3Fv%3Dprojects",
  );
  await expect(page.getByLabel("密码")).toHaveCount(0);
  await expect(page.getByText("无法登录")).toHaveCount(0);
});

test("Owner invitation preauthorizes an email without issuing a local secret", async ({ page }) => {
  let inviteBody: unknown = null;
  await page.route("**/v1/me", (route) => route.fulfill({ json: admitted("founder", ["account.manage"]) }));
  await page.route("**/v1/account/access", (route) => route.fulfill({ json: {
    ok: true, tenant_id: "tenant-main", principal_id: "founder", tenant_role: "owner",
    capabilities: ["account.manage"], access_revision: 1, permission_revision: 1,
    memberships: [{ scope_kind: "tenant", scope_ref: "tenant://tenant-main", role: "owner", revision: 1 }],
  } }));
  await page.route("**/v1/account/accounts", (route) => route.fulfill({ json: {
    ok: true, tenant_id: "tenant-main", users: [],
  } }));
  await page.route("**/v1/account/permission-catalog", (route) => route.fulfill({ json: {
    ok: true, catalog: { version: 2, profiles: [], capabilities: [], role_derived_capabilities: [] },
  } }));
  await page.route("**/v1/account/accounts/identity-invite", async (route) => {
    inviteBody = route.request().postDataJSON();
    await route.fulfill({ status: 201, json: {
      ok: true, email: "partner@example.test", expires_at: "2026-11-06T00:00:00Z",
      user: {
        id: "partner-a", display_name: "Partner A", account_role: "member", status: "invited",
        tenant_role: "member", membership_status: "pending", membership_revision: 1,
        permission_profile: "full-collaborator", permission_overrides: {}, permission_revision: 1,
        effective_permissions: [], project_memberships: [],
      },
    } });
  });

  await page.goto("/?v=onboarding&connection_view=members");
  await page.getByLabel("账号 ID").fill("partner-a");
  await page.getByLabel("登录邮箱").fill("partner@example.test");
  await page.getByLabel("显示名称").fill("Partner A");
  await page.getByRole("button", { name: "授权邮箱" }).click();
  await expect(page.getByRole("status")).toContainText("partner-a 已等待登录");
  expect(inviteBody).toEqual({
    user_id: "partner-a", email: "partner@example.test", display_name: "Partner A",
  });
  await expect(page.getByText(/邀请码|重置链接/)).toHaveCount(0);
});
