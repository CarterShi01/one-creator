import { expect, test } from "@playwright/test";
import { mockM5Api, mockProbeApi } from "./fixtures";

test("resident adapter commands come from deployment catalog without engine allowlists", async ({ page }) => {
  await mockProbeApi(page);
  await mockM5Api(page);
  await page.route("**/api/runtime/connection-setup", (route) => route.fulfill({ json: {
    bootstrap_command: null, windows_claude_command: null, connect_command: null,
    provider_url: null, can_open_workbench: true, sso_enabled: false,
    managed_agent_launchers: ["copilot", "custom-runtime"].map((agent) => ({
      agent, label: agent === "copilot" ? "GitHub Copilot" : "Custom runtime",
      strategy: "sdk", resume: "cold", command: `oc agent ${agent}`,
      resume_command: `oc agent ${agent} --resume`,
      check_command: `oc agent check ${agent}`,
      prepare_command: `oc agent prepare ${agent}`,
      resident_command: `oc agent ${agent} --background`,
    })),
  } }));
  await page.goto("/?v=onboarding&connection_view=add");
  const section = page.getByRole("region", { name: "常驻 Agent 适配" });
  await expect(section).toBeVisible();
  await expect(section).toContainText("不代表本机已经登录或有调用额度");
  for (const [label, name] of [["GitHub Copilot", "copilot"], ["Custom runtime", "custom-runtime"]]) {
    await section.getByText(label, { exact: true }).click();
    await expect(section.locator("code").filter({ hasText: `oc agent ${name} --background` })).toBeVisible();
    await expect(section.locator("code").filter({ hasText: `oc agent check ${name}` })).toBeVisible();
  }
  await expect(section).toContainText("冷恢复");
});