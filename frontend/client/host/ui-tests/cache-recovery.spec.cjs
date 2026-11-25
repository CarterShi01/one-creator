"use strict";

const { test, expect } = require("@playwright/test");
const { _electron: electron } = require("playwright");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { createCredentialStore } = require("../lib/credential-store.cjs");

test("second native launch displays cached content before any HTTP response and retains it offline", async ({}, info) => {
  const summary = "上次已经读过的消息";
  const message = {
    schema: "oc.message/1", message_id: "msg_0123456789abcdef01234567",
    ref: "message://msg_0123456789abcdef01234567", recipient_ref: "principal://alice",
    producer_id: "operations.health", source_event_key: "cache-fixture", message_type: "operations.component.red",
    kind: "action_required", priority: "high", summary, instruction: "核对上次的结果。",
    subject_refs: [], evidence_refs: [], completion_policy: "source", state: "open",
    occurred_at: "2026-11-12T00:00:00Z", received_at: "2026-11-12T00:00:00Z",
    resolved_at: null, withdrawn_at: null, withdraw_reason: null, revision: 1, payload_digest: "a".repeat(64),
  };
  let hold = false;
  let responses = 0;
  let requests = 0;
  const pending = new Set();
  const server = http.createServer((request, response) => {
    requests += 1;
    if (hold) { pending.add(response); response.on("close", () => pending.delete(response)); return; }
    const url = new URL(request.url, "http://127.0.0.1");
    const reply = (status, body) => {
      responses += 1;
      response.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
    };
    if (url.pathname === "/v1/server-info") return reply(200, { schema: "oc.server-info/1", api_contract: 1, product_version: "fixture" });
    if (url.pathname === "/v1/me") return reply(200, {
      login_required: true, authed: true, user: "alice",
      principal: { kind: "founder", id: "alice", identity: null, permissions: [], permission_revision: 1, access_revision: 0 },
    });
    // 自动化 › 消息 reads the message as the person sees it: typed, and waiting for them.
    const hub = { schema: "oc.message-view/1", message, disposition: null, effective_disposition: "unread",
      observed_at: "2026-11-12T00:00:00Z", type: { id: "alert", name: "系统告警", handling: "tell" },
      module: "system", waiting_on: "you", unseen: false, decision: null };
    const quiet = Object.fromEntries(["project", "work", "team", "system", "automation"].map((name) => [name, { waiting: 0, unseen: 0 }]));
    if (url.pathname === "/v1/automation/messages") return reply(200, {
      ok: true, schema: "oc.automation-messages/1", messages: [hub], count: 1, truncated: false, observed_at: "2026-11-12T00:00:00Z",
    });
    if (url.pathname === "/v1/attention") return reply(200, {
      ok: true, schema: "oc.attention/1", items: [hub], waiting: 1,
      modules: { ...quiet, system: { waiting: 1, unseen: 0 } }, observed_at: "2026-11-12T00:00:00Z",
    });
    return reply(404, { error: "not_found" });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const profile = info.outputPath("profile");
  fs.mkdirSync(path.join(profile, "connection"), { recursive: true });
  fs.writeFileSync(path.join(profile, "connection", "fixture.json"), JSON.stringify({
    mode: "join", endpoint: origin, phase: "ready", viewerOnly: true, history: [],
  }));
  createCredentialStore({
    file: path.join(profile, "oc-device-sessions.json"),
    encrypt: (value) => Buffer.from(value), decrypt: (value) => value.toString(),
  }).set(origin, { token: "oc_app_session_cache_fixture", account: "alice", label: "cache-fixture" });
  const launch = async () => {
    const env = {
      ...process.env, OC_DESKTOP_TEST: "1", OC_DESKTOP_TEST_STATE: profile,
      OC_DESKTOP_TEST_RUNTIME: path.join(__dirname, "runtime-fixture.cjs"),
    };
    delete env.ELECTRON_RUN_AS_NODE;
    return electron.launch({
      ...(process.env.OC_DESKTOP_ELECTRON_PATH ? { executablePath: process.env.OC_DESKTOP_ELECTRON_PATH } : {}),
      args: [path.resolve(__dirname, ".."), "--disable-gpu"], env,
    });
  };
  let app;
  try {
    app = await launch();
    let page = await app.firstWindow();
    // The home is 项目; open 自动化 › 消息 in-app so the next launch restores it.
    await expect(page.getByRole("navigation", { name: "业务导航" })).toBeVisible();
    await page.evaluate(() => {
      window.history.pushState(null, "", "/cockpit?v=automation&automation_view=messages");
      window.dispatchEvent(new Event("cockpit-route-change"));
    });
    await expect(page.getByText(summary, { exact: true })).toBeVisible();
    await expect.poll(() => page.evaluate(async () => {
      const cached = await window.oc.queryPersistence.restore();
      const keys = cached.client?.clientState.queries.map((query) => query.queryKey[0]) ?? [];
      return keys.includes("hub");
    })).toBe(true);
    await app.close();
    app = null;
    hold = true;
    responses = 0;
    requests = 0;
    app = await launch();
    page = await app.firstWindow();
    await expect(page).toHaveURL("oc-app://workspace/cockpit?v=automation&automation_view=messages");
    await expect(page.getByText(summary, { exact: true })).toBeInViewport();
    await expect.poll(() => requests).toBeGreaterThan(0);
    expect(responses).toBe(0);
    for (const response of pending) response.destroy();
    await expect(page.locator(".oc-cache-status")).toContainText("当前离线");
    await expect(page.locator(".oc-cache-status")).toHaveCount(1);
    await expect(page.locator(".oc-desktop-workspace__offline")).toHaveCount(0);
    await expect(page.getByText(summary, { exact: true })).toBeVisible();
    expect(responses).toBe(0);
  } finally {
    if (app) await app.close();
    for (const response of pending) response.destroy();
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
});
