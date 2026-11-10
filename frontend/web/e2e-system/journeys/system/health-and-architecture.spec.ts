import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J10 Persona 区分数据源、存储、连接与双 Role Map 的运行事实", journey({
  id: "J10", area: "system", risk: "high", cases: ["C090", "C091", "C092"], modes: ["contract", "full"], evidence: "deployed",
}), async ({ page }, testInfo) => {
  test.setTimeout(300_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await test.step("C090 数据源与存储健康是两个明确视角", async () => {
      await enter(page, "/?v=onboarding&system=health", "数据源健康");
      await expect(page.getByText("事实台账")).toBeVisible();
      if (mode === "contract") {
        await expect(page.getByRole("status")).toContainText("部分来源暂时不可用");
        await expect(page.getByRole("button", { name: /不可达 storage/ })).toBeVisible();
      } else {
        await expect(page.getByRole("button").filter({ hasText: /正常|不可达|未知|异常/ }).first()).toBeVisible();
      }
      await page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link", { name: "存储" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "存储健康" })).toBeVisible();
      await expect(page.getByText("刷新只重新读取现有收据，不会运行 doctor。", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C090", step: "health-boundaries", visible: "数据源状态与只读存储收据没有混成一个绿色状态",
        authority: { source_routes: ["/v1/storage/health", "/v1/operations/catalog"], doctor_run: false, environment: mode }, founder_review: "异常、未知与不可达是否一眼可区分",
      });
    });

    await test.step("C091 连接诊断展示真实 authority，并对空或不可达状态 fail closed", async () => {
      await page.getByRole("navigation", { name: "健康工作视角" }).getByRole("link", { name: "连接诊断" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "连接诊断" })).toBeVisible();
      if (mode === "contract") {
        const host = page.locator("article.oc-machine-diagnostic").filter({ hasText: "System E2E Host" });
        await expect(page.getByText("1 项机器观测 · 仅用于排障", { exact: true })).toBeVisible();
        await expect(host.getByRole("heading", { name: "System E2E Host" })).toBeVisible();
        await expect(host).toContainText("machine://core-host");
        await expect(host).toContainText("在线");
        await expect(host).toContainText("Pi");
        await expect(host).toContainText("可用");
        await expect(page.getByText("Agent 运行服务", { exact: true })).toBeVisible();
      } else {
        await expect(page.locator("article.oc-machine-diagnostic, .oc-machine-empty, .oc-machine-warning").first()).toBeVisible();
      }
      await checkpoint(page, testInfo, timeline, {
        case_id: "C091", step: "connection-diagnosis", visible: mode === "contract" ? "连接诊断显示隔离 Provider 的真实 Machine、在线状态和 Pi 可用性" : "连接诊断明确呈现观测、空状态或不可达状态，不伪造连接事实",
        authority: mode === "contract" ? { source: "Agent 运行服务", machine_ref: "machine://core-host", status: "online", agent: "Pi", usable: true } : { source: "runtime connection authority" },
        founder_review: "机器关联、连接状态与 Agent 可用性是否清楚分层；异常时是否能指导下一步排障",
      });
    });

    await test.step("C092 声明架构与运行命令面可独立切换和恢复", async () => {
      await enter(page, "/?v=onboarding&system=architecture", /系统架构|能力架构|架构/);
      const tabs = page.getByRole("navigation", { name: "架构工作视角" });
      await expect(tabs.getByRole("link", { name: "声明架构" })).toHaveAttribute("aria-current", "page");
      await tabs.getByRole("link", { name: "运行命令面" }).click();
      await expect(page).toHaveURL(/role_surface=runtime/);
      await page.reload({ waitUntil: "domcontentloaded", timeout: 30_000 });
      await expect(page.getByRole("navigation", { name: "架构工作视角" }).getByRole("link", { name: "运行命令面" })).toHaveAttribute("aria-current", "page");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C092", step: "role-maps-separated", visible: "Architecture disclosure 与 Runtime command surface 使用独立可恢复页签",
        authority: { route_surface: "runtime" }, founder_review: "结构披露与可执行能力的边界是否容易理解",
      });
    });

    expect(transport).toEqual(expect.arrayContaining([
      // The system status page is composed in the browser from these two OC App reads.
      expect.objectContaining({ method: "GET", path: "/v1/storage/health", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/operations/catalog", status: 200 }),
      expect.objectContaining({ method: "GET", path: "/v1/system/role-map", status: 200 }),
    ]));
  } finally {
    await attachJourneyEvidence(testInfo, "J10", mode, timeline, transport);
  }
});
