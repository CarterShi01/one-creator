import { expect, test } from "@playwright/test";

test.skip(process.env.OC_UI_CONTRACT_LOGIN_MODE !== "partner", "requires the explicit partner login server mode");

test("Partner logs in, sees full capabilities, and has no account-management surface", async ({ page }) => {
  await page.goto("/?v=onboarding&system=my-permissions");
  await page.getByLabel("用户名").fill("bob");
  await page.getByLabel("密码", { exact: true }).fill("member-test-password");
  await page.getByRole("button", { name: "进入", exact: true }).click();

  await expect(page.getByRole("heading", { name: "我的能力", exact: true })).toBeVisible();
  await expect(page.getByText("助理", { exact: true }).last()).toBeVisible();
  await expect(page.getByText("执行台", { exact: true }).last()).toBeVisible();
  await expect(page.getByRole("tab", { name: "成员与权限" })).toHaveCount(0);
  await expect(page.getByText("Bob", { exact: true })).toHaveCount(0);

  await page.goto("/?v=assistant");
  await expect(page.getByRole("heading", { name: /助理|Hermes/ }).first()).toBeVisible();

  await page.goto("/?v=workbench&workbench=execution");
  await expect(page.getByTitle("执行台")).toBeVisible();
  await expect(page.getByText(/首次使用|完成登录/)).toHaveCount(0);
});

test("Invitation fragment opens activation directly and is removed from the address bar", async ({ page }) => {
  await page.goto("/#invite=good-invite-code");
  await expect(page.getByLabel("邀请码")).toHaveValue("good-invite-code");
  await expect(page).not.toHaveURL(/invite=/);
  await page.getByLabel("设定密码(至少 8 位)").fill("new-partner-password");
  await page.getByLabel("再输一次").fill("new-partner-password");
  await page.getByRole("button", { name: "激活并进入" }).click();
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  await expect(page.getByText("bob", { exact: true }).first()).toBeVisible();
});
