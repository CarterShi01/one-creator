import { expect, test } from "@playwright/test";

function session(turns: Array<{ question: string; run_id: string; at: string }> = []) {
  return {
    schema_version: 1,
    id: "sess_1",
    hermes_session_id: null,
    runtime: "hermes",
    preview: turns[0]?.question ?? "",
    created_at: "2026-08-13T00:00:00Z",
    updated_at: "2026-08-13T00:00:01Z",
    flow_ids: [],
    turns,
  };
}

test("Action Chat 与 WebUI 同构投影 approval、clarify choices 和终态", async ({ page }) => {
  const turns: Array<{ question: string; run_id: string; at: string }> = [];
  let startBody: Record<string, unknown> | null = null;
  let approvalBody: Record<string, unknown> | null = null;
  let clarifyBody: Record<string, unknown> | null = null;
  let eventRequest = 0;
  let releaseApproval!: () => void;
  let releaseClarify!: () => void;
  const approvalResponded = new Promise<void>((resolve) => { releaseApproval = resolve; });
  const clarifyResponded = new Promise<void>((resolve) => { releaseClarify = resolve; });

  await page.route("**/api/sessions", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ session: session() }) });
      return;
    }
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ groups: [] }) });
  });
  await page.route("**/api/sessions/sess_1/turns", async (route) => {
    const body = route.request().postDataJSON() as { question: string; run_id: string };
    turns.push({ ...body, at: "2026-08-13T00:00:01Z" });
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ session: session(turns) }) });
  });
  await page.route("**/api/agent/runs", async (route) => {
    startBody = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        run_id: "run_1",
        session_id: "sess_1",
        status: "started",
        last_event_id: null,
        terminal_state: null,
        active_controls: [],
        pending_approval_id: null,
        pending_clarify_id: null,
      }),
    });
  });
  await page.route("**/api/agent/runs/run_1/approval", async (route) => {
    approvalBody = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) });
    releaseApproval();
  });
  await page.route("**/api/agent/runs/run_1/clarify", async (route) => {
    clarifyBody = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ok: true }) });
    releaseClarify();
  });
  await page.route("**/api/agent/runs/run_1/events*", async (route) => {
    eventRequest += 1;
    if (eventRequest === 2) await approvalResponded;
    if (eventRequest >= 3) await clarifyResponded;
    const frame = eventRequest === 1
      ? {
          kind: "events",
          cursor: "ev_1",
          status: "awaiting_approval",
          events: [{
            event_id: "ev_1", seq: 1, run_id: "run_1", session_id: "sess_1",
            type: "approval.requested", created_at: 1, terminal: false,
            payload: {
              approval_id: "ap_1",
              description: "创建日报 Cron",
              command: "oc cron create daily-report",
              pattern_keys: ["oc cron *"],
              choices: ["once", "session", "always", "deny"],
            },
          }],
        }
      : eventRequest === 2
        ? {
            kind: "events",
            cursor: "ev_2",
            status: "awaiting_clarify",
            events: [{
              event_id: "ev_2", seq: 2, run_id: "run_1", session_id: "sess_1",
              type: "clarify.requested", created_at: 2, terminal: false,
              payload: {
                clarify_id: "cq_1",
                question: "使用哪个时区？",
                choices_offered: ["Asia/Shanghai", "UTC"],
                input_mode: "single",
              },
            }],
          }
        : {
            kind: "events",
            cursor: "ev_6",
            status: "completed",
            events: [
              { event_id: "ev_3", seq: 3, run_id: "run_1", session_id: "sess_1", type: "message.delta", created_at: 3, terminal: false, payload: { delta: "Cron 已创建" } },
              { event_id: "ev_4", seq: 4, run_id: "run_1", session_id: "sess_1", type: "title.updated", created_at: 4, terminal: false, payload: { title: "创建日报 Cron" } },
              { event_id: "ev_5", seq: 5, run_id: "run_1", session_id: "sess_1", type: "usage.final", created_at: 5, terminal: false, payload: { total_tokens: 165 } },
              { event_id: "ev_6", seq: 6, run_id: "run_1", session_id: "sess_1", type: "run.completed", created_at: 6, terminal: true, payload: { status: "completed" } },
            ],
          };
    await route.fulfill({
      status: 200,
      headers: { "content-type": "text/event-stream", "cache-control": "no-store" },
      body: `data: ${JSON.stringify(frame)}\n\n`,
    });
  });

  await page.goto("/?v=act");
  const chat = page.getByRole("region", { name: "后台 agent 对话" });
  const composer = chat.locator(".oc-agent-composer textarea");
  await composer.fill("每天九点提醒我看日报");
  await chat.getByRole("button", { name: "发送", exact: true }).click();

  await expect(chat).toHaveAttribute("data-run-status", "awaiting_approval");
  await expect(chat.getByRole("region", { name: "待批准" })).toContainText("oc cron create daily-report");
  await expect(chat.getByRole("button", { name: "始终允许" })).toBeVisible();
  expect(startBody).toMatchObject({ session_id: "sess_1", message: "每天九点提醒我看日报" });
  await chat.getByRole("button", { name: "始终允许" }).click();
  expect(approvalBody).toEqual({ approval_id: "ap_1", choice: "always" });

  await expect(chat.getByRole("region", { name: "待澄清" })).toContainText("使用哪个时区？");
  await expect(chat.getByRole("button", { name: /1\s+Asia\/Shanghai/ })).toBeVisible();
  await expect(chat.getByRole("button", { name: /其他/ })).toBeVisible();
  await chat.getByRole("button", { name: /1\s+Asia\/Shanghai/ }).click();
  expect(clarifyBody).toEqual({ clarify_id: "cq_1", response: "Asia/Shanghai" });

  await expect(chat.getByText("Cron 已创建")).toBeVisible();
  await expect(chat.getByRole("heading", { name: "创建日报 Cron" })).toBeVisible();
  await expect(chat.getByText("165 tokens")).toBeVisible();
  await expect(chat.getByText("本会话历史 · 1 轮")).toBeVisible();
});
