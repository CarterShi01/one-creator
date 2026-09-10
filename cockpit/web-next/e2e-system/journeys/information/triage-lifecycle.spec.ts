import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode } from "../../support/persona";

test("J06 Founder 完成信息分诊、Officer 委派与知识读取沉淀", journey({
  id: "J06", area: "information", risk: "high", cases: ["C050", "C051", "C052", "C053", "C054", "C055"], smoke: true,
}), async ({ page }, testInfo) => {
  test.setTimeout(240_000);
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  const summary = "系统 E2E：确认健康收据的异常状态";
  let informationEventId = "";
  observeTransport(page, transport);
  try {
    await test.step("C051 把一条真实外部事件交给 Information Officer", async () => {
      const eventTitle = "系统 E2E：请 Officer 核验这条外部请求";
      await enter(page, "/?today_view=external", "外部消息");
      await expect(page.getByText("独立 Information Hermes 环境", { exact: false })).toBeVisible();
      await page.getByRole("button", { name: new RegExp(eventTitle) }).click();
      await expect(page.getByRole("heading", { name: eventTitle })).toBeVisible();
      await expect(page.getByText("system-e2e-connector", { exact: true })).toBeVisible();

      const delegated = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/information/process");
      await page.getByRole("button", { name: "交给 Officer 处理" }).click();
      const response = await delegated;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { event_id?: string; run?: { run_id?: string; status?: string; information_event_id?: string } };
      expect(payload.event_id).toMatch(/^info_/);
      informationEventId = String(payload.event_id);
      expect(payload.run).toMatchObject({
        run_id: "run_51515151515151515151515151515151", status: "queued", information_event_id: payload.event_id,
      });
      await expect(page.getByRole("status")).toContainText("Officer 已接收 · run_51515151515151515151515151515151");
      await checkpoint(page, testInfo, timeline, {
        case_id: "C051", step: "information-officer-delegated", visible: "外部事件详情展示来源与阶段，显式委派后显示可追踪的 Officer run ID",
        authority: { event_id: payload.event_id, processor: "information-hermes", run_id: payload.run?.run_id, run_status: "queued" }, founder_review: "委派前是否知道 Officer 会做什么，委派后的运行身份与下一步是否足够清楚",
      });
    });

    await test.step("C055 Officer 完成富化、判断、Outbox 送达与回执", async () => {
      await expect.poll(async () => {
        await page.reload();
        return page.locator("aside.oc-m6-information-state").textContent();
      }, { timeout: 60_000, intervals: [500, 1_000, 2_000] }).toContain("P1 · 送达");
      const detail = page.locator("aside.oc-m6-information-state");
      await expect(detail).toContainText("Officer 已核验：这是需要回复的系统 E2E 请求");
      await expect(detail).toContainText("系统 E2E：请 Officer 核验这条外部请求");
      await expect(detail).toContainText("reply");
      await expect(detail.getByText("送达状态", { exact: true })).toBeVisible();
      await expect(detail.getByText("delivered", { exact: true })).toBeVisible();
      await expect(detail).toContainText("feishu://message/om_system_e2e_delivered");
      await expect(detail.getByRole("button", { name: "交给 Officer 处理" })).toHaveCount(0);
      await checkpoint(page, testInfo, timeline, {
        case_id: "C055", step: "officer-outbox-delivered", visible: "同一外部事件展示富化正文、Officer reply 判断、送达状态与 Feishu receipt，且不能重复委派",
        authority: { event_id: informationEventId, stages: ["received", "enriched", "triaged", "actioned", "delivered"], delivery_id: "delivery_system_e2e_officer", receipt_ref: "feishu://message/om_system_e2e_delivered", transport: "transactional Outbox worker" },
        founder_review: "一条外部消息是否能从收取连续走到送达；判断、正文、Outbox 与平台回执是否形成可信证据链",
      });
    });

    await test.step("C050 选择业务信号并完成个人判断", async () => {
      await enter(page, "/", "待我处理");
      await page.getByRole("button", { name: new RegExp(summary) }).click();
      await expect(page.getByRole("heading", { name: summary })).toBeVisible();
      const marked = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/triage");
      // Source-resolved alerts cannot be falsely completed from the inbox;
      // the only personal triage operation is an explicit snooze.
      await page.getByRole("button", { name: "稍后处理" }).click();
      expect((await marked).status()).toBe(200);
      await expect(page.getByRole("button", { name: "撤销稍后" })).toBeVisible();
      await page.reload();
      await expect(page.getByRole("button", { name: "撤销稍后" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C050", step: "triage-persisted", visible: "个人完成标记在整页刷新后仍保留，源业务信号没有被篡改",
        authority: { preference: "snoozed", source_signal: "open" }, founder_review: "稍后处理与源端解决的区别是否足够明确",
      });
    });

    await test.step("C050 撤销完成并恢复待处理状态", async () => {
      const restored = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/triage");
      await page.getByRole("button", { name: "撤销稍后" }).click();
      expect((await restored).status()).toBe(200);
      await expect(page.getByRole("button", { name: "稍后处理" })).toBeVisible();
      await page.reload();
      await expect(page.getByRole("button", { name: "稍后处理" })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C050", step: "triage-restored", visible: "撤销后刷新仍回到待处理状态",
        authority: { preference: "open", source_signal: "open" }, founder_review: "撤销是否可发现，恢复结果是否符合直觉",
      });
    });

    await test.step("C053 Founder 从 Task 证据审阅知识候选并批准沉淀", async () => {
      const promotionId = "kpr_00000000000000000000000000000053";
      await page.goto(`/?v=map&kind=projects&obj=project%3Asystem-e2e&ptab=knowledge&promotion=${promotionId}`);
      await expect(page.getByRole("heading", { level: 1, name: "系统端到端验证" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "系统 E2E：来源核验规则" })).toBeVisible();
      await expect(page.getByText("项目研究结论必须引用一手来源", { exact: false })).toBeVisible();
      await expect(page.getByText("memory://project/system-e2e/tasks/9001/context/findings.md", { exact: true })).toBeVisible();
      await checkpoint(page, testInfo, timeline, {
        case_id: "C053", step: "promotion-evidence-reviewed", visible: "知识候选同时展示正文、Root Task、目标位置、Founder 策略和 findings 来源",
        authority: { promotion_id: promotionId, state: "pending", task_id: "9001", target_location: "desk" }, founder_review: "批准前的正文、来源与保存位置是否足以判断这条知识值得长期保留",
      });

      const approved = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/projects/system-e2e/knowledge/promotions/${promotionId}/decision`);
      await page.getByRole("button", { name: "批准并沉淀" }).click();
      const response = await approved;
      expect(response.status()).toBe(200);
      const payload = await response.json() as { promotion?: { state?: string; revision?: number; receipt?: { location?: string } } };
      expect(payload.promotion).toMatchObject({ state: "applied", revision: 2, receipt: { location: "desk" } });
      await expect(page.getByText("已写入长期文档，来源引用随正文保留。", { exact: true })).toBeVisible();

      await page.getByRole("navigation", { name: "项目材料" }).getByRole("link", { name: "文档" }).click();
      await page.locator(".oc-m5-document-policy").getByRole("button", { name: /^产品 / }).click();
      const document = page.locator(".oc-m5-document-entries").getByRole("button", { name: /source-policy\.md/ });
      await expect(document).toBeVisible();
      await document.click();
      const documentBody = page.locator("article").filter({
        has: page.getByRole("heading", { level: 2, name: "source-policy.md" }),
      });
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
      await page.goto("/?v=memory&knowledge=notebook&notebook=source");
      await expect(page.getByRole("heading", { level: 1, name: "人的笔记" })).toBeVisible();
      await page.getByRole("button", { name: "＋ 快速记下" }).click();
      await expect(page.getByRole("heading", { level: 2, name: "快速记下" })).toBeVisible();
      await page.getByLabel("标题").fill("System E2E 即时记录");
      await page.getByLabel("正文").fill("Founder 在 Cockpit Next 中记录一条可追溯的真实 Notebook 正文。");
      const captured = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === "/api/notebook/capture");
      await page.getByRole("button", { name: "写入 Notebook" }).click();
      const response = await captured;
      expect(response.status()).toBe(201);
      const payload = await response.json() as { relpath?: string; ref?: string; note_kind?: string };
      const relpath = String(payload.relpath ?? "");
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
      await page.goto("/?v=memory&knowledge=notebook&notebook=source");
      await expect(page.getByRole("heading", { level: 1, name: "人的笔记" })).toBeVisible();
      await page.getByRole("searchbox", { name: "查找人的笔记" }).fill("founder-review-path");
      const note = page.getByRole("button", { name: /founder-review-path\.md/ });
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

    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/triage" && item.status === 200)).toHaveLength(2);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/information/process" && item.status === 201)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "GET" && item.path === "/api/information" && item.status === 200).length).toBeGreaterThanOrEqual(2);
    expect(transport.filter((item) => item.method === "POST" && item.path === "/api/notebook/capture" && item.status === 201)).toHaveLength(1);
    expect(transport.filter((item) => item.method === "POST"
      && item.path.endsWith("/knowledge/promotions/kpr_00000000000000000000000000000053/decision") && item.status === 200)).toHaveLength(1);
  } finally {
    await attachJourneyEvidence(testInfo, "J06", mode, timeline, transport);
  }
});
