"use strict";

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { gunzipSync } = require("node:zlib");

test("native diagnostics join a click, HTTP request, server request id and exported local file", async ({}, info) => {
  const ids = [];
  const server = http.createServer((request, response) => {
    const pathname = new URL(request.url, "http://127.0.0.1").pathname;
    if (["/v1/me", "/v1/work/tasks"].includes(pathname)) ids.push(request.headers["x-request-id"]);
    const body = pathname === "/v1/server-info"
      ? { schema: "oc.server-info/1", api_contract: 1, product_version: "fixture" }
      : pathname === "/v1/me"
        ? { login_required: false, authed: false, principal: null, private: "not for the log" }
        : { ok: true, private: "not for the log" };
    response.writeHead(pathname === "/v1/work/tasks" ? 409 : 200, {
      "content-type": "application/json", "x-request-id": request.headers["x-request-id"],
    }).end(JSON.stringify(body));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const state = info.outputPath("profile");
  const output = info.outputPath("diagnostics.jsonl.gz");
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  let app;
  try {
    app = await electron.launch({
      ...(process.env.OC_DESKTOP_ELECTRON_PATH ? { executablePath: process.env.OC_DESKTOP_ELECTRON_PATH } : {}),
      args: [path.resolve(__dirname, ".."), "--disable-gpu"], env,
    });
    await app.evaluate(({ shell, dialog }, file) => {
      shell.openExternal = async () => {};
      dialog.showSaveDialog = async () => ({ canceled: false, filePath: file });
    }, output);
    const page = await app.firstWindow();
    await expect(page.locator("#choose-join")).toBeVisible();
    await page.locator("#choose-join").click();
    await page.locator("#choose-from-account").click();
    await expect(page.locator("#account-note")).toContainText("已在浏览器中打开你的账户");
    const operationId = await page.evaluate(async () => {
      const snapshot = await window.oc.diagnostics.read();
      return snapshot.records.findLast((record) => record.type === "action").operationId;
    });
    expect(operationId).toMatch(/^[a-f0-9-]{36}$/);
    const origin = `http://127.0.0.1:${server.address().port}`;
    await page.evaluate(async ({ origin, operationId }) => {
      await window.oc.server.invoke("connect-view", { endpoint: origin, confirmed: true });
      await window.oc.api.request({
        path: "/v1/me?input=private", method: "GET", operationId,
        headers: { authorization: "private", cookie: "private" },
      });
      await window.oc.api.request({ path: "/v1/work/tasks", operationId });
    }, { origin, operationId });
    expect(ids).toHaveLength(2);
    for (const id of ids) expect(id).toMatch(/^[a-f0-9-]{36}$/);

    await page.evaluate(() => {
      window.history.pushState(null, "", "/cockpit?v=settings&settings_view=diagnostics");
      window.dispatchEvent(new Event("cockpit-route-change"));
    });
    // 应用设置 › 诊断 is a page, not a dialog.
    await expect(page).toHaveURL(/v=settings&settings_view=diagnostics/);
    const panel = page.getByRole("region", { name: "诊断" });
    await expect(panel).toBeVisible();
    await panel.getByLabel("按操作号筛选").fill(operationId);
    await panel.getByRole("button", { name: "刷新日志" }).click();
    await expect(panel.getByRole("region", { name: "只读操作日志" })).toContainText(ids[0]);
    await panel.getByRole("button", { name: "导出诊断日志", exact: true }).click();
    await expect.poll(() => fs.existsSync(output)).toBe(true);
    const text = gunzipSync(fs.readFileSync(output)).toString();
    const records = text.trim().split("\n").map(JSON.parse);
    expect(records.some((record) => record.type === "action" && record.operationId === operationId)).toBe(true);
    expect(records.some((record) => record.type === "request" && record.operationId === operationId
      && record.content.requestId === ids[0] && record.content.status === 200)).toBe(true);
    expect(records.some((record) => record.type === "request" && record.operationId === operationId
      && record.content.requestId === ids[1] && record.content.status === 409)).toBe(true);
    expect(text).not.toMatch(/private|authorization|cookie|not for the log/);
    const bridge = await page.evaluate(() => ({
      node: typeof require, secret: window.oc.token, session: window.oc.diagnostics.capturesRequests,
    }));
    expect(bridge).toEqual({ node: "undefined", secret: undefined, session: true });
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
  }
});
