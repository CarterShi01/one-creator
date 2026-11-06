"use strict";

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const path = require("node:path");
const http = require("node:http");

async function fillIndexConfiguration(page) {
  await page.locator("#index-endpoint").fill("https://embeddings.example/v1");
  await page.locator("#index-key").fill("fixture-index-secret");
  await page.locator("#index-model").fill("fixture-embedding-model");
  await page.locator("#index-dimension").fill("1536");
}

async function launch(state) {
  const env = {
    ...process.env,
    OC_DESKTOP_TEST: "1",
    OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({
    args: [path.resolve(__dirname, ".."), "--disable-gpu"],
    env,
  });
  const page = await app.firstWindow();
  await expect(page.getByRole("button", { name: "加入已有 OC", exact: false })).toBeVisible();
  return { app, page };
}

test("visible first-run, explicit join, persisted connection and isolated Workspace", async ({}, info) => {
  const identity = http.createServer((_req, res) => {
    res.setHeader("content-type", "text/html");
    res.end("<!doctype html><h1>Existing Workspace</h1>");
  });
  await new Promise((resolve) => identity.listen(0, "127.0.0.1", resolve));
  const identityOrigin = `http://127.0.0.1:${identity.address().port}`;
  const server = http.createServer((_req, res) => {
    res.writeHead(302, { location: `${identityOrigin}/authenticated` });
    res.end();
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  let app;
  try {
    const launched = await launch(info.outputPath("state"));
    app = launched.app;
    const page = launched.page;
    await expect(page.locator("#phase")).toHaveText("尚未建立或加入");
    await page.locator("#choose-join").click();
    await page.locator("#endpoint").fill(origin);
    await page.locator("#join-consent").check();
    await page.getByRole("button", { name: "检查并连接", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("需要完成授权");
    await expect(page.locator("#connection-detail")).toContainText(origin);
    await expect(page.locator("#start")).toBeHidden();
    await expect(page.locator("#stop")).toBeHidden();
    const refused = await page.evaluate(async () => {
      try { await window.oc.invoke("join", { endpoint: "https://other.example" }); return false; }
      catch { return true; }
    });
    expect(refused).toBe(true);
    await page.locator("#connect-agent").click();
    await expect(page.locator("#phase")).toHaveText("连接可用");
    const remoteWindow = app.waitForEvent("window");
    await page.locator("#workspace").click();
    const remote = await remoteWindow;
    await expect(remote.getByRole("heading", { name: "Existing Workspace" })).toBeVisible();
    await expect(remote).toHaveURL(`${identityOrigin}/authenticated`);
    expect(await remote.evaluate(() => ({
      native: typeof window.oc, node: typeof window.require,
    }))).toEqual({ native: "undefined", node: "undefined" });
    await app.evaluate(({ Menu }) => Menu.getApplicationMenu().items[0].submenu.items[0].click());
    await expect.poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().filter((item) => item.isVisible()).length)).toBe(1);
    await page.screenshot({ path: info.outputPath("joined.png"), fullPage: true });
    await app.close();
    app = null;
    const resumed = await launchPersisted(info.outputPath("state"));
    app = resumed.app;
    await expect(resumed.page.locator("#phase")).toHaveText("连接可用");
    await expect(resumed.page.locator("#connection-detail")).toContainText(origin);
  } finally {
    if (app) await app.close();
    await new Promise((resolve) => server.close(resolve));
    await new Promise((resolve) => identity.close(resolve));
  }
});

async function launchPersisted(state) {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: state,
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  return { app, page: await app.firstWindow() };
}

test("failed local prerequisites remain visible and do not establish a brain", async ({}, info) => {
  const { app, page } = await launch(info.outputPath("state"));
  try {
    await expect(page.locator("#phase")).toHaveText("尚未建立或加入");
    await page.locator("#choose-create").click();
    await fillIndexConfiguration(page);
    await page.locator("#create-consent").check();
    await page.getByRole("button", { name: "建立 OC", exact: true }).click();
    await expect(page.locator("#feedback")).toContainText("未建立本地主脑");
    await expect(page.locator("#phase")).toHaveText("尚未建立或加入");
    await expect(page.locator("#configured")).toBeHidden();
    await expect(page.locator("#index-key")).toHaveValue("");
    await expect(page.locator("#diagnostics")).not.toContainText("fixture-index-secret");
    await page.screenshot({ path: info.outputPath("prerequisite-failure.png"), fullPage: true });
  } finally { await app.close(); }
});

test("real Python runtime opens an isolated fresh product without a running OC service", async ({}, info) => {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1",
    OC_DESKTOP_TEST_STATE: info.outputPath("real-runtime-state"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  delete env.OC_DESKTOP_TEST_RUNTIME;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("尚未建立或加入");
    await expect(page.locator("#choose-create")).toBeVisible();
    await expect(page.locator("#choose-join")).toBeVisible();
    await expect(page.locator("#feedback")).not.toHaveAttribute("data-error", "true");
  } finally { await app.close(); }
});

test("background is explicit and stop failure prevents a success-shaped exit", async ({}, info) => {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_CLOSE: "1",
    OC_DESKTOP_FIXTURE_STOP_FAIL: "1", OC_DESKTOP_TEST_STATE: info.outputPath("close-state"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("尚未建立或加入");
    await page.locator("#choose-join").click();
    await page.locator("#endpoint").fill("https://oc.example");
    await page.locator("#join-consent").check();
    await page.getByRole("button", { name: "检查并连接", exact: true }).click();
    await expect(page.locator("#phase")).toHaveText("需要完成授权");
    await app.evaluate(({ dialog, BrowserWindow }) => {
      dialog.showMessageBox = async () => ({ response: 1 });
      BrowserWindow.getAllWindows()[0].close();
    });

    await expect.poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isVisible())).toBe(false);
    await app.evaluate(({ Menu }) => Menu.getApplicationMenu().items[0].submenu.items[0].click());
    await expect.poll(() => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isVisible())).toBe(true);
    await app.evaluate(({ dialog, BrowserWindow }) => {
      globalThis.stopError = null;
      dialog.showMessageBox = async () => ({ response: 2 });
      dialog.showErrorBox = (_title, message) => { globalThis.stopError = message; };
      BrowserWindow.getAllWindows()[0].close();
    });
    await expect.poll(() => app.evaluate(() => globalThis.stopError)).toContain("无法确认本机执行已停止");
    expect(await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isVisible())).toBe(true);
  } finally {
    await app.evaluate(() => { delete process.env.OC_DESKTOP_TEST_CLOSE; });
    await app.close();
  }
});

test("unreadable backend is an explicit error, not endless loading or a new brain", async ({}, info) => {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1",
    OC_DESKTOP_FIXTURE_STATUS_FAIL: "1", OC_DESKTOP_TEST_STATE: info.outputPath("broken-state"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("状态未读取");
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
    await expect(page.locator("#first-run")).toBeHidden();
    await expect(page.locator("#configured")).toBeHidden();
  } finally { await app.close(); }
});

test("first-owner continuation is not confused with Agent device approval", async ({}, info) => {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1",
    OC_DESKTOP_FIXTURE_OWNER_REQUIRED: "1", OC_DESKTOP_TEST_STATE: info.outputPath("owner-state"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#phase")).toHaveText("尚未建立或加入");
    await page.locator("#choose-create").click();
    await fillIndexConfiguration(page);
    await page.locator("#create-consent").check();
    await page.getByRole("button", { name: "建立 OC", exact: true }).click();
    await expect(page.locator("#authorization-title")).toHaveText("完成这份 OC 的首次身份设置");
    await expect(page.getByRole("button", { name: "继续首次身份设置" })).toBeVisible();
    await expect(page.locator("#agent-step")).not.toHaveAttribute("open", "");
    await expect(page.locator("#connection-title")).toHaveText("这台电脑承载你的 OC");
    await expect(page.locator("#index-key")).toHaveValue("");
    await expect(page.locator("#diagnostics")).not.toContainText("fixture-index-secret");
  } finally { await app.close(); }
});

test("installation blockers are resolved before asking for local configuration secrets", async ({}, info) => {
  const env = {
    ...process.env, OC_DESKTOP_TEST: "1",
    OC_DESKTOP_FIXTURE_DOCTOR_FAIL: "1", OC_DESKTOP_TEST_STATE: info.outputPath("doctor-state"),
    OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
  };
  delete env.ELECTRON_RUN_AS_NODE;
  const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
  try {
    const page = await app.firstWindow();
    await expect(page.locator("#choose-create")).toBeVisible();
    await page.locator("#choose-create").click();
    await expect(page.locator("#feedback")).toContainText("Docker 运行环境未就绪");
    await expect(page.locator("#feedback")).toHaveAttribute("data-error", "true");
    await expect(page.locator("#indexing-config")).toBeHidden();
    await expect(page.locator("#create-submit")).toBeDisabled();
  } finally { await app.close(); }
});

for (const fail of [false, true]) {
  test(`uninstall preparation ${fail ? "retains failed authority and does not claim safety" : "confirms removal while preserving data"}`, async ({}, info) => {
    const env = {
      ...process.env, OC_DESKTOP_TEST: "1",
      OC_DESKTOP_TEST_STATE: info.outputPath("uninstall-state"),
      OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
      OC_DESKTOP_FIXTURE_UNINSTALL_FAIL: fail ? "1" : "0",
    };
    delete env.ELECTRON_RUN_AS_NODE;
    const app = await electron.launch({ args: [path.resolve(__dirname, ".."), "--disable-gpu"], env });
    try {
      const page = await app.firstWindow();
      await expect(page.locator("#choose-join")).toBeVisible();
      await page.locator("#choose-join").click();
      await page.locator("#endpoint").fill("https://oc.example");
      await page.locator("#join-consent").check();
      await page.getByRole("button", { name: "检查并连接", exact: true }).click();
      await expect(page.locator("#phase")).toHaveText("需要完成授权");
      await page.getByText("卸载前准备", { exact: true }).click();
      await page.locator("#uninstall-consent").check();
      await page.locator("#prepare-uninstall").click();
      if (fail) {
        await expect(page.locator("#feedback")).toContainText("卸载准备未完成");
        await expect(page.locator("#configured")).toBeVisible();
        await expect(page.locator("#feedback")).not.toContainText("可以关闭 OC");
      } else {
        await expect(page.locator("#feedback")).toContainText("卸载准备已完成，数据已保留");
        await expect(page.locator("#first-run")).toBeVisible();
      }
    } finally { await app.close(); }
  });
}
