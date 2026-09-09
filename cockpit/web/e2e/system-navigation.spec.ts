import { expect, test } from "@playwright/test";

const role = (ref: string, name: string) => ({
  ref,
  name,
  description: `${name} description`,
  instructions: `${name} instructions`,
  uses: [],
  sources: [],
  roles: [],
  skills: [],
  tools: [],
});

test("系统与设置收口文件、健康与双 MCP 系统架构", async ({ page }) => {
  await page.route("**/api/system/role-map", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      schema: "oc.mcp-role-map/1",
      content_digest: "fixture",
      surfaces: [
        {
          id: "architecture",
          label: "Architecture MCP",
          server_ref: "architecture",
          endpoint: "/architecture/mcp",
          execution: "disclosure-only",
          gateway_tools: ["query"],
          prompts: ["architecture"],
          counts: { role: 1, skill: 0, tool: 0 },
          roots: [role("role://architecture", "系统架构师")],
        },
        {
          id: "runtime",
          label: "Runtime MCP",
          server_ref: "runtime",
          endpoint: "/mcp",
          execution: "runtime",
          gateway_tools: ["execute"],
          prompts: ["runtime"],
          counts: { role: 1, skill: 0, tool: 0 },
          roots: [role("role://runtime", "运行负责人")],
        },
      ],
    }),
  }));

  await page.goto("/?v=onboarding");
  await expect(page.getByRole("heading", { level: 1, name: "系统与设置" })).toBeVisible();
  const tabs = page.getByRole("tablist", { name: "系统设置视图" });
  await expect(tabs.getByRole("tab")).toHaveCount(6);
  expect(await tabs.getByRole("tab").allTextContents()).toEqual([
    "连接", "文件", "健康", "我的能力", "成员与权限", "系统架构",
  ]);

  await tabs.getByRole("tab", { name: "文件" }).click();
  await expect(page).toHaveURL(/system=files/);
  await expect(page.getByRole("heading", { level: 2, name: "文件" })).toBeVisible();
  await expect(page.getByText("desk://", { exact: false }).first()).toBeVisible();

  await tabs.getByRole("tab", { name: "系统架构" }).click();
  await expect(page).toHaveURL(/system=map/);
  const surfaces = page.getByRole("tablist", { name: "MCP 命令面" });
  await expect(surfaces.getByRole("tab", { name: "Architecture MCP" })).toBeVisible();
  await expect(surfaces.getByRole("tab", { name: "Runtime MCP" })).toBeVisible();
});

test("旧文件入口迁移到系统与设置的文件子页", async ({ page }) => {
  await page.goto("/?v=desk");
  await expect(page).toHaveURL(/v=onboarding/);
  await expect(page).toHaveURL(/system=files/);
  await expect(page.getByRole("heading", { level: 2, name: "文件" })).toBeVisible();
});

test("Role 图谱 URL 恢复命令面与精确节点", async ({ page }) => {
  await page.route("**/api/system/role-map", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      schema: "oc.mcp-role-map/1", content_digest: "fixture",
      surfaces: [{
        id: "runtime", label: "Runtime MCP", server_ref: "runtime", endpoint: "/mcp",
        execution: "runtime", gateway_tools: ["execute"], prompts: ["runtime"],
        counts: { role: 1, skill: 0, tool: 0 }, roots: [role("role://runtime", "运行负责人")],
      }],
    }),
  }));
  await page.goto("/?v=onboarding&system=map&role_surface=runtime&role_ref=role%3A%2F%2Fruntime");
  await expect(page.getByRole("heading", { level: 2, name: "运行负责人" })).toBeVisible();
  await expect(page).toHaveURL(/role_ref=role%3A%2F%2Fruntime/);
});
