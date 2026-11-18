import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J10 Persona 区分数据源、存储与双 Role Map 的运行事实", journey({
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

    await test.step("C091 健康收据对空或不可达状态 fail closed", async () => {
      const tabs = page.getByRole("navigation", { name: "健康工作视角" });
      if (mode === "contract") {
        await expect(page.getByText("Authority 明确返回了空健康台账。", { exact: true })).toBeVisible();
        await tabs.getByRole("link", { name: "数据源" }).click();
        await page.getByRole("button", { name: /不可达 storage/ }).click();
        const detail = page.locator("article.oc-m6-health-detail");
        await expect(detail.getByRole("heading", { name: "storage" })).toBeVisible();
        await expect(detail).toContainText("不可达");
        await expect(detail).toContainText("状态边界");
      } else {
        const empty = page.getByText("Authority 明确返回了空健康台账。", { exact: true });
        const row = page.locator(".oc-m6-health-index > button").first();
        if (await row.isVisible().catch(() => false)) {
          await row.click();
          await expect(page.locator("article.oc-m6-health-detail")).toBeVisible();
        } else {
          await expect(empty).toBeVisible();
        }
      }
      await checkpoint(page, testInfo, timeline, {
        case_id: "C091", step: "health-receipt-fail-closed", visible: mode === "contract" ? "空存储收据和不可达数据源均按 authority 原样呈现" : "健康台账明确呈现观测、空状态或不可达状态，不伪造运行事实",
        authority: mode === "contract" ? { storage_receipts: 0, source: "storage", status: "unavailable" } : { source: "runtime health receipts" },
        founder_review: "空、未知与不可达是否清楚分层；异常时是否不会被误解成健康",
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
