import { expect, test } from "@playwright/test";

test("Founder can manage three-person capabilities without internal auth jargon", async ({ page }) => {
  await page.goto("/?v=onboarding&system=members");

  await expect(page.getByRole("heading", { name: "成员与权限", exact: true })).toBeVisible();
  await expect(page.getByText("Alice", { exact: true })).toBeVisible();
  await expect(page.getByText("Bob", { exact: true })).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "bob：助理" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "bob：账号管理（固定）" })).not.toBeChecked();

  await page.getByLabel("账号 ID").fill("partner-chen");
  await page.getByLabel("显示名称").fill("Chen");
  await page.getByRole("button", { name: "邀请 Partner" }).click();
  await expect(page.getByText("partner-chen 的邀请码已生成")).toBeVisible();
  await expect(page.getByText("invite-once-demo", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "设备" }).nth(1).click();
  await expect(page.getByRole("heading", { name: "Bob 的设备与访问凭据" })).toBeVisible();
  await expect(page.getByText("bob-laptop", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "撤销", exact: true }).click();
  await expect(page.getByText("当前没有有效设备或访问凭据。")).toBeVisible();

  await expect(page.getByText(/scope|session_epoch|Contexture Tool/i)).toHaveCount(0);
});

test("Members capability matrix remains usable on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?v=onboarding&system=members");
  await expect(page.getByRole("heading", { name: "成员与权限", exact: true })).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "bob：助理" })).toBeVisible();
});
