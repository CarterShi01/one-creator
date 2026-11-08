import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J06 Founder 复核 Information owner、未接入处理器与知识读取沉淀", journey({
  id: "J06", area: "information", risk: "high", cases: ["C050", "C051", "C052", "C053", "C054", "C055"], smoke: true,
}), async ({ page }, testInfo) => {
  test.setTimeout(600_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const summary = "系统 E2E：确认健康收据的异常状态";
  let informationEventId = "";
  observeTransport(page, transport);
  try {
    await test.step("C051 未接入外部处理器时保留 Information 权威事件", async () => {
      const eventTitle = "系统 E2E：请 Officer 核验这条外部请求";
      await enter(page, "/?today_view=external", "外部消息");
      await expect(page.getByText("External Information processor is not connected", { exact: false })).toBeVisible();
      await page.getByRole("button", { name: new RegExp(eventTitle) }).click();
      await expect(page.getByRole("heading", { name: eventTitle })).toBeVisible();
      await expect(page.getByText("system-e2e-connector", { exact: true })).toBeVisible();
      const primaryBox = await page.locator(".oc-floorplan__primary").boundingBox();
      const pipelineBox = await page.locator(".oc-m6-information__pipeline").boundingBox();
      const detailBox = await page.locator(".oc-floorplan__detail").boundingBox();
      expect(primaryBox).not.toBeNull();
      expect(pipelineBox).not.toBeNull();
      expect(detailBox).not.toBeNull();
      expect(pipelineBox!.width).toBeLessThanOrEqual(primaryBox!.width + 1);
      expect(primaryBox!.x + primaryBox!.width).toBeLessThanOrEqual(detailBox!.x + 1);

      const response = await page.context().request.get("/v1/information/events?limit=100");
      expect(response.ok()).toBeTruthy();
      const payload = await response.json() as { owner: string; processor: { status: string }; events: { event_id: string; payload: { text?: string } }[] };
      expect(payload.owner).toBe("information");
      expect(payload.processor.status).toBe("unavailable");
      informationEventId = payload.events.find((event) => event.payload.text === eventTitle)?.event_id ?? "";
      expect(informationEventId).toMatch(/^info_/);
      await expect(page.getByRole("button", { name: "正在交给 Officer" })).toBeDisabled();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C051", step: "information-owner-without-processor", visible: "Information 保留权威事件；外部处理器未接入时不能伪造委派或 run。",
        authority: { event_id: informationEventId, owner: payload.owner, processor_status: payload.processor.status }, founder_review: "权威事件与外部执行者是否明确分离",
      });
    });

    await test.step("C055 刷新保留原始事件且不伪造送达", async () => {
      await page.reload();
      const detail = page.locator("aside.oc-m6-information-state");
      await expect(detail).toContainText("系统 E2E：请 Officer 核验这条外部请求");
      await expect(detail.getByRole("button", { name: "正在交给 Officer" })).toBeDisabled();
      await expect(detail).not.toContainText("feishu://message/om_system_e2e_delivered");
      await expect(page.getByText("Officer 已接收", { exact: false })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C055", step: "unprocessed-event-survives-refresh", visible: "未处理原文刷新后仍可读，没有虚构外部 Agent 运行或送达回执。",
        authority: { event_id: informationEventId, owner: "information", delivery_claimed: false },
        founder_review: "未接入状态是否不会被展示为已执行成功",
      });
    });

    await test.step("C050 选择业务消息并记录个人已读状态", async () => {
      await enter(page, "/", "待我处理");
      await page.getByRole("button", { name: new RegExp(summary) }).click();
      await expect(page.getByRole("heading", { name: summary })).toBeVisible();
      const marked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/messages/msg_ec65b278915b2f4aa491222f/read");
      await page.getByRole("button", { name: "标记已读" }).click();
      expect((await marked).status()).toBe(200);
      await expect(page.getByText("READ", { exact: true })).toBeVisible();
      await page.reload();
      await expect(page.getByText("READ", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C050", step: "message-read-persisted", visible: "个人已读事实在整页刷新后仍保留，需源端解决的 Message 仍保持开放",
        authority: { disposition: "read", message_state: "open", owner: "Message" }, founder_review: "已读与源端解决的区别是否足够明确",
      });
    });

    await test.step("C053 Founder 从 Task 证据审阅知识候选并批准沉淀", async () => {
      const promotionId = "kpr_00000000000000000000000000000053";
      await page.goto(`/?v=map&kind=projects&obj=project%3Asystem-e2e&ptab=content&content_view=review&promotion=${promotionId}`);
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "系统 E2E：来源核验规则" })).toBeVisible();
      await expect(page.getByText("项目研究结论必须引用一手来源", { exact: false })).toBeVisible();
      await expect(page.getByText("project://system-e2e/work/tasks/9001/context/findings.md", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C053", step: "promotion-evidence-reviewed", visible: "知识候选同时展示正文、Root Task、目标位置、Founder 策略和 findings 来源",
        authority: { promotion_id: promotionId, state: "pending", task_id: "9001", target_location: "project-resource" }, founder_review: "批准前的正文、来源与保存位置是否足以判断这条知识值得长期保留",
      });

      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/project-knowledge/decision");
      await page.getByRole("button", { name: "批准并沉淀" }).click();
      const response = await approved;
      expect(response.status()).toBe(200);
      expect(response.request().postDataJSON()).toMatchObject({ promotion_id: promotionId, decision: "approve" });
      const payload = await response.json() as { promotion?: { state?: string; revision?: number; receipt?: { location?: string } } };
      expect(payload.promotion).toMatchObject({ state: "applied", revision: 2, receipt: { location: "project-resource" } });
      await expect(page.getByText("已写入长期文档，来源引用随正文保留。", { exact: true })).toBeVisible();

      await page.getByRole("navigation", { name: "项目页面" }).getByRole("link", { name: "内容" }).click();
      await page.getByRole("navigation", { name: "内容视图" }).getByRole("link", { name: "长期文档" }).click();
      await page.getByRole("button", { name: /^分类 product/ }).click();
      const document = page.getByRole("button", { name: /^文件 source-policy\.md/ }).first();
      await expect(document).toBeVisible();
      await document.click();
      const documentBody = page.locator("article.oc-m5-resource-document");
      await expect(documentBody).toContainText("OC provenance");
      await expect(documentBody).toContainText(`Promotion: project-knowledge://${promotionId}`);
      await page.reload();
      await expect(page.getByText("项目研究结论必须引用一手来源", { exact: false })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C053", step: "promotion-applied-and-readable", visible: "批准后项目产品文档可见，正文保留 Promotion、Task 与 findings 溯源，刷新后仍存在",
        authority: { promotion_id: promotionId, state: "applied", target_ref: "project://system-e2e/context/product/source-policy.md" }, founder_review: "沉淀后的文档是否出现在预期项目位置，溯源信息是否够用但不过度干扰阅读",
      });
    });

    await test.step("C052 在 Cockpit Next 快速记录并立即读回 Notebook 原文", async () => {
      await page.goto("/?v=notebook&notebook=source");
      await expect(page.getByRole("heading", { level: 1, name: "笔记", exact: true })).toBeVisible();
      await page.getByRole("button", { name: "＋ 快速记下" }).click();
      await expect(page.getByRole("heading", { level: 2, name: "快速记下" })).toBeVisible();
      await page.getByLabel("标题").fill("System E2E 即时记录");
      await page.getByLabel("正文").fill("Founder 在 Cockpit Next 中记录一条可追溯的真实 Notebook 正文。");
      const captured = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/v1/notebook/captures");
      await page.getByRole("button", { name: "写入 Notebook" }).click();
      const response = await captured;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { path?: string; ref?: string; note_kind?: string };
      const relpath = String(payload.path ?? "");
      expect(payload).toMatchObject({ note_kind: "fleeting", ref: `notebook://${relpath}` });
      expect(relpath).toMatch(/^inbox\/.+-fleeting\.md$/);
      await expect(page).toHaveURL(new RegExp(`note=${encodeURIComponent(relpath)}`));
      const reader = page.locator("article").filter({ hasText: `notebook://${relpath}` });
      await expect(reader).toContainText("System E2E 即时记录");
      await expect(reader).toContainText("Founder 在 Cockpit Next 中记录一条可追溯的真实 Notebook 正文。");
      await page.reload();
      await expect(page.locator("article").filter({ hasText: `notebook://${relpath}` })).toContainText("System E2E 即时记录");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C052", step: "notebook-captured-and-read", visible: "快速记录写入后直接打开 Authority 原文，刷新仍保持同一路径与正文",
        authority: { note_kind: "fleeting", ref: payload.ref, path_generated_by_server: true, persisted: true }, founder_review: "快速记录是否足够轻，写入后的落点、原文和归属是否立即明确",
      });
    });

    await test.step("C054 从 Notebook 索引按需读取人的原始笔记", async () => {
      await page.goto("/?v=notebook&notebook=source");
      await expect(page.getByRole("heading", { level: 1, name: "笔记", exact: true })).toBeVisible();
      await page.getByRole("searchbox", { name: "查找人的笔记" }).fill("founder-review-path");
      const note = page.getByRole("treeitem", { name: /founder-review-path\.md/ });
      await expect(note).toBeVisible();
      await note.click();
      const reader = page.locator("article").filter({
        has: page.getByRole("heading", { level: 2, name: "founder-review-path.md" }),
      });
      await expect(reader).toContainText("只在 Cockpit Next 中复核自动 Journey 留下的可见业务结果。");
      await expect(reader).toContainText("notebook://e2e/founder-review-path.md");
      await page.reload();
      await expect(page.locator("article").filter({
        has: page.getByRole("heading", { level: 2, name: "founder-review-path.md" }),
      })).toContainText("只在 Cockpit Next 中复核自动 Journey 留下的可见业务结果。");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C054", step: "notebook-source-read", visible: "人的 Notebook 先返回索引，选择后按需读取原文，并在整页刷新后恢复同一笔记",
        authority: { ref: "notebook://e2e/founder-review-path.md", body: "on-demand", persisted: true }, founder_review: "原始笔记与 OC 长期记忆的归属差异是否明确，索引与正文阅读是否顺手",
      });
    });

    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/v1/messages/msg_ec65b278915b2f4aa491222f/read" && item.status === 200)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/v1/information/process")).toHaveLength(0);
    expect(transport.filter((item) => item.method === "GET" && item.path === "/v1/information/events" && item.status === 200).length).toBeGreaterThanOrEqual(2);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/v1/notebook/captures" && item.status === 201)).toHaveLength(1);
    // The promotion id now travels in the request body (checked on the response wait above).
    expect(transport.filter((item) => item.method === "POST"
      && item.path === "/v1/project-knowledge/decision" && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J06", mode, timeline, transport);
  }
});
