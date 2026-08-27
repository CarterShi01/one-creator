import { expect, test } from "@playwright/test";

const detail = {
  id: "312",
  title: "dumper 接 usage 探头",
  assignee: "dev",
  status: "running",
  run_id: 9012,
  body: "只在点开后返回的 Card 正文",
  result: null,
  parents: [{ id: "299", result: "上游已完成" }],
  comments: [{ author: "qa", body: "请补一条负例" }],
  attachments: [{ filename: "evidence.txt", content_type: "text/plain", size: 12 }],
};

test("Card 正文只在点击图节点后按需读取，关闭后不留在页面", async ({ page }) => {
  let detailReads = 0;
  await page.route("**/api/board/card/312?board=one-creator%2Fwi_fixture_projection-cockpit", async (route) => {
    detailReads += 1;
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(detail) });
  });

  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A312");
  expect(detailReads).toBe(0);
  await expect(page.getByText(detail.body)).toHaveCount(0);

  await page.getByRole("button", { name: "查看 Card 详情:dumper 接 usage 探头" }).click();
  await expect(page.getByRole("dialog", { name: "dumper 接 usage 探头" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Card 正文" })).toContainText(detail.body);
  await expect(page.getByRole("region", { name: "Card 评论" })).toContainText("请补一条负例");
  await expect(page.getByRole("region", { name: "Card 附件" })).toContainText("evidence.txt");
  expect(detailReads).toBeGreaterThanOrEqual(1);

  await page.getByRole("button", { name: "关闭 Card 详情" }).click();
  await expect(page.getByText(detail.body)).toHaveCount(0);
});

test("Card 动作先 preview；stale complete 单次提交且不自动重试", async ({ page }) => {
  let detailReads = 0;
  let writes = 0;
  let submitted: Record<string, unknown> | null = null;
  await page.route("**/api/board/card/312?board=one-creator%2Fwi_fixture_projection-cockpit", async (route) => {
    detailReads += 1;
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(detail) });
  });
  await page.route("**/api/board/action", async (route) => {
    writes += 1;
    submitted = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ok: false, stale: true, note: "这张卡已被推进，请刷新后重新决定。" }),
    });
  });

  await page.goto("/?v=run&run=one-creator%2Fwi_fixture_projection-cockpit%3A312");
  await page.getByRole("button", { name: "查看 Card 详情:dumper 接 usage 探头" }).click();
  const dialog = page.getByRole("dialog", { name: "dumper 接 usage 探头" });
  await expect(dialog.getByRole("button", { name: "预览评论" })).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "预览完成" })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "预览阻塞" })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "预览作废" })).toBeDisabled();
  await dialog.getByLabel("阻塞 / 作废原因").fill("目标已撤销");
  await expect(dialog.getByRole("button", { name: "预览作废" })).toBeEnabled();

  await dialog.getByLabel("完成结果").fill("完成并通过验收");
  await dialog.getByRole("button", { name: "预览完成" }).click();
  await expect(dialog.getByRole("region", { name: "动作预览" })).toContainText("完成 Card");
  expect(writes).toBe(0);

  await dialog.getByRole("button", { name: "确认执行" }).click();
  await expect(dialog.getByRole("status")).toContainText("这张卡已被推进");
  expect(writes).toBe(1);
  expect(submitted).toEqual({
    action: "board.complete",
    board: "one-creator/wi_fixture_projection-cockpit",
    task_id: "312",
    result: "完成并通过验收",
    expected_run_id: 9012,
  });
  // once stale, only a read refresh is allowed — never silently firing a second write
  expect(detailReads).toBeGreaterThanOrEqual(2);
  expect(writes).toBe(1);
});

test("WorkItem root 子图复用同一个 Card 抽屉", async ({ page }) => {
  await page.route("**/api/board/card/318?board=one-creator%2Fwi_fixture_projection-cockpit", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ...detail, id: "318", title: "意图白名单补 team 分支", run_id: null }),
    });
  });
  await page.goto("/?v=workitem&workitem=wi_fixture_projection");
  await page.getByRole("button", { name: "查看 Card 详情:意图白名单补 team 分支" }).click();
  const dialog = page.getByRole("dialog", { name: "意图白名单补 team 分支" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("当前没有活跃 run，不能完成或阻塞。")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "预览完成" })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "预览阻塞" })).toBeDisabled();
});
