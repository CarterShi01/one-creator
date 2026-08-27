import { expect, test } from "@playwright/test";

test("WorkItem 业务控制可编辑、要求修改、验收并二次确认取消", async ({ page }) => {
  const requests: Array<{ url: string; body: Record<string, unknown> }> = [];
  await page.route("**/api/work-items/**", async (route) => {
    if (route.request().method() === "GET") {
      const response = await route.fetch();
      const pageData = await response.json();
      pageData.item.revision = 5;
      pageData.item.business_status = "active";
      pageData.item.execution_state = "awaiting-acceptance";
      pageData.item.execution_summary = { total: 4, done: 4, running: 0, blocked: 0, ready: 0, complete: true };
      pageData.item.exceptions = [];
      if (pageData.graph) pageData.graph.cards = pageData.graph.cards.map((card: Record<string, unknown>) => ({ ...card, status: "done", run_id: null }));
      return route.fulfill({ response, contentType: "application/json", body: JSON.stringify(pageData) });
    }
    requests.push({ url: route.request().url(), body: route.request().postDataJSON() });
    const accepting = route.request().url().endsWith("/accept");
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
      ok: true,
      revision: 8,
      ...(accepting ? { receipt: { ok: true, ref: "record://workitem/wi_fixture_awaiting/accepted" } } : {}),
    }) });
  });
  await page.goto("/?v=workitem&workitem=wi_fixture_projection");
  const controls = page.getByRole("region", { name: "人的控制动作" });
  await expect(controls).toContainText("版本 5");

  await controls.getByRole("button", { name: "修改目标与判据" }).click();
  await controls.getByLabel("标题").fill("Cockpit 人控闭环");
  await controls.getByRole("button", { name: "保存变更" }).click();
  await expect(controls.getByRole("status")).toContainText("工作范围已更新");
  expect(requests[0].url).toContain("/api/work-items/wi_fixture_projection/update");
  expect(requests[0].body).toMatchObject({ expected_revision: 5, title: "Cockpit 人控闭环" });

  await controls.getByRole("button", { name: "要求修改" }).click();
  await controls.getByLabel("需要改什么").fill("补充移动端验收证据");
  await controls.getByRole("button", { name: "提交修改要求" }).click();
  await expect(controls.getByRole("status")).toContainText("修改要求已写入");
  expect(requests[1].url).toContain("/api/work-items/wi_fixture_projection/request-revision");
  expect(requests[1].body).toMatchObject({ expected_revision: 5, feedback: "补充移动端验收证据" });

  await expect(controls.getByRole("button", { name: "接受结果" })).toBeEnabled();
  await controls.getByRole("button", { name: "接受结果" }).click();
  await expect(controls.getByRole("status")).toContainText("已接受结果，验收收据已落账");
  await expect(controls.getByText("验收收据", { exact: true })).toBeVisible();
  expect(requests[2].url).toContain("/api/work-items/wi_fixture_projection/accept");
  expect(requests[2].body).toMatchObject({ expected_revision: 5 });

  await controls.getByRole("button", { name: "取消工作" }).click();
  await expect(controls.getByText("将先取消执行子图，再关闭业务工作项。")).toBeVisible();
  await controls.getByRole("button", { name: "确认取消" }).click();
  expect(requests[3].url).toContain("/api/work-items/wi_fixture_projection/cancel");
});

test("破损 Ledger 先由人确认，并把索引和 CAS 版本送到权威接口", async ({ page }) => {
  let body: Record<string, unknown> | null = null;
  await page.route("**/api/work-items/**/ledger/acknowledge", async (route) => {
    body = route.request().postDataJSON();
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"ok":true,"revision":4}' });
  });
  await page.goto("/?v=workitem&workitem=wi_fixture_running");
  const controls = page.getByRole("region", { name: "人的控制动作" });
  await expect(controls).toContainText("1 条未解决问题阻断验收");
  const history = controls.getByRole("region", { name: "决策记录" });
  await expect(history.getByRole("heading", { name: "决策记录", level: 4 })).toBeVisible();
  await expect(history.getByText("判据未满足", { exact: true })).toBeVisible();
  await expect(history.getByText("Context 编译结果仍缺少回链", { exact: true })).toBeVisible();
  await expect(history.getByText("待处理 · 阻断验收", { exact: true })).toBeVisible();
  await expect(controls.getByRole("button", { name: "接受结果" })).toBeDisabled();
  await controls.getByRole("button", { name: "确认已处理" }).click();
  await expect(controls.getByRole("status")).toContainText("已确认这些问题得到处理");
  // The browser addresses by opaque id; Panel resolves the principal-scoped
  // authority ref and deliberately refuses a client-supplied ref.
  expect(body).toMatchObject({
    expected_revision: 3,
    indexes: [0],
  });
  expect(body).not.toHaveProperty("workitem_ref");
});

test("CAS 冲突以可恢复错误呈现，不假装保存成功", async ({ page }) => {
  await page.route("**/api/work-items/**/update", (route) => route.fulfill({
    status: 409, contentType: "application/json", body: '{"error":"revision_conflict","detail":"stale revision"}',
  }));
  await page.goto("/?v=workitem&workitem=wi_fixture_projection");
  const controls = page.getByRole("region", { name: "人的控制动作" });
  await controls.getByRole("button", { name: "修改目标与判据" }).click();
  await controls.getByLabel("标题").fill("并发改动");
  await controls.getByRole("button", { name: "保存变更" }).click();
  await expect(controls.getByRole("alert")).toContainText("已被其他操作更新，请刷新后再试");
  await expect(controls.getByRole("status")).toHaveCount(0);
});
