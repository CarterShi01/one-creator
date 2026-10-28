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
  await page.route("**/api/me", (route) => route.fulfill({ json: admitted("founder", ["account.manage"]) }));
  await page.goto("/");
  await expect(page.getByRole("link", { name: /使用手册/ })).toHaveAttribute("href", "/handbook/06-daily-loop.html");

  await page.goto("/?v=onboarding&connection_view=members");
  await expect(page.getByRole("link", { name: /使用手册/ })).toHaveAttribute("href", "/handbook/14-owner-administration.html");
});

test("admission supports neutral recovery and a fragment-only password reset", async ({ page }) => {
  let authed = false;
  let requested = "";
  await page.route("**/api/me", (route) => route.fulfill({ json: authed ? admitted("partner-a") : anonymous() }));
  await page.route("**/api/password-reset/request", async (route) => {
    requested = String(route.request().postDataJSON().user_id);
    await route.fulfill({ status: 202, json: { ok: true, accepted: true } });
  });
  await page.goto("/?v=map&kind=projects");
  await page.getByRole("button", { name: "无法登录" }).click();
  await page.getByLabel("账号 ID").fill("partner-a");
  await page.getByRole("button", { name: "提交恢复请求" }).click();
  await expect(page.getByText("如果账号存在，Owner 会看到请求")).toBeVisible();
  expect(requested).toBe("partner-a");

  await page.route("**/api/password-reset", async (route) => {
    expect(route.request().postDataJSON()).toEqual({ code: "oc_reset_fixture", password: "replacement-password" });
    authed = true;
    await route.fulfill({ json: { ok: true, user: "partner-a", principal: admitted("partner-a").principal } });
  });
  await page.goto("/?v=map&kind=projects#reset=oc_reset_fixture");
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
  await page.getByLabel("设置密码").fill("replacement-password");
  await page.getByLabel("再次输入").fill("replacement-password");
  await page.getByRole("button", { name: "设置新密码并进入" }).click();
  await expect(page.getByRole("button", { name: "进入 Cockpit" })).toHaveCount(0);
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
});

test("invite activation and first-Owner bootstrap use one-time fragment secrets", async ({ page }) => {
  let authed = false;
  await page.route("**/api/me", (route) => route.fulfill({ json: authed ? admitted("first-owner", ["account.manage"]) : anonymous() }));
  await page.route("**/api/activate", async (route) => {
    expect(route.request().postDataJSON()).toEqual({ code: "INVITE-ONE", password: "invite-password" });
    authed = true;
    await route.fulfill({ json: { ok: true, user: "first-owner", principal: admitted("first-owner").principal } });
  });
  await page.goto("/?v=map&kind=projects#invite=INVITE-ONE");
  await expect(page).toHaveURL(/\?v=map&kind=projects$/);
  await page.getByLabel("设置密码").fill("invite-password");
  await page.getByLabel("再次输入").fill("invite-password");
  await page.getByRole("button", { name: "激活并进入" }).click();
  await expect(page.getByRole("button", { name: "进入 Cockpit" })).toHaveCount(0);

  authed = false;
  await page.route("**/api/bootstrap/status", async (route) => {
    expect(route.request().postDataJSON()).toEqual({ code: "oc_bootstrap_fixture" });
    await route.fulfill({ json: { ok: true, state: "available" } });
  });
  await page.route("**/api/bootstrap", async (route) => {
    expect(route.request().postDataJSON()).toEqual({
      code: "oc_bootstrap_fixture", user_id: "first-owner",
      display_name: "First Owner", password: "bootstrap-password",
    });
    authed = true;
    await route.fulfill({ json: { ok: true, user: "first-owner", principal: admitted("first-owner").principal } });
  });
  await page.goto("/app#bootstrap=oc_bootstrap_fixture");
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByText("建立首个 Owner", { exact: true })).toBeVisible();
  await page.getByLabel("账号 ID").fill("first-owner");
  await page.getByLabel("显示名称").fill("First Owner");
  await page.getByLabel("设置密码").fill("bootstrap-password");
  await page.getByLabel("再次输入").fill("bootstrap-password");
  await page.getByRole("button", { name: "建立 Owner 并进入" }).click();
  await expect(page.getByRole("link", { name: /使用手册/ })).toBeVisible();
});

test("Owner previews a password reset before issuing its one-time link", async ({ page }) => {
  let writes = 0;
  await page.route("**/api/me", (route) => route.fulfill({ json: admitted("founder", ["account.manage"]) }));
  await page.route("**/api/my-permissions", (route) => route.fulfill({ json: {
    ok: true, tenant_id: "tenant-main", principal_id: "founder", tenant_role: "owner",
    capabilities: ["account.manage"], access_revision: 1, permission_revision: 1,
    memberships: [{ scope_kind: "tenant", scope_ref: "tenant://tenant-main", role: "owner", revision: 1 }],
  } }));
  await page.route("**/api/members", (route) => route.fulfill({ json: {
    ok: true,
    tenant_id: "tenant-main",
    users: [{
      id: "partner-a", display_name: "Partner A", account_role: "member", status: "active",
      tenant_role: "member", membership_status: "active", membership_revision: 1,
      permission_profile: "full-collaborator", permission_overrides: {}, permission_revision: 1,
      effective_permissions: [], project_memberships: [],
    }],
    password_reset_requests: [{ user_id: "partner-a", requested_at: "2026-09-13T08:00:00Z", expires_at: "2026-09-14T08:00:00Z" }],
    catalog: { version: 2, profiles: [], capabilities: [], role_derived_capabilities: [] },
  } }));
  await page.route("**/api/members/password-reset", async (route) => {
    writes += 1;
    expect(route.request().postDataJSON()).toEqual({ user_id: "partner-a", ttl_minutes: 30 });
    await route.fulfill({ status: 201, json: { ok: true, code: "oc_reset_member_fixture", expires_in: 1800, user: { id: "partner-a" } } });
  });
  await page.goto("/?v=onboarding&connection_view=members");
  await expect(page.getByText("请求恢复")).toBeVisible();
  await page.getByRole("button", { name: "签发重置" }).click();
  await expect(page.getByText("为 partner-a 签发密码重置链接？")).toBeVisible();
  expect(writes).toBe(0);
  await page.getByRole("button", { name: "确认签发" }).click();
  await expect(page.getByText("partner-a 的密码重置链接")).toBeVisible();
  await expect(page.getByText(/\/app#reset=oc_reset_member_fixture/)).toBeVisible();
  expect(writes).toBe(1);
});
