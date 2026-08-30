import { expect, test } from "@playwright/test";
import { parseUiActionCall } from "../../contract/ui-action.js";
import type { AgentEvent } from "../../contract/agent.js";
import { emptyAgentTurn, reduceEvent } from "../src/agent/runState.js";
import { normalizeWorkbenchUrl, workbenchSessionUrl } from "../src/workbench-url.js";

test("Workbench URL 拒绝凭据、query、fragment 和不安全协议", () => {
  expect(normalizeWorkbenchUrl("https://runtime.example.test/")).toBe("https://runtime.example.test/");
  expect(normalizeWorkbenchUrl("https://user:secret@runtime.example.test/")).toBeNull();
  expect(normalizeWorkbenchUrl("https://runtime.example.test/?token=secret")).toBeNull();
  expect(normalizeWorkbenchUrl("https://runtime.example.test/#ticket=secret")).toBeNull();
  expect(normalizeWorkbenchUrl("javascript:alert(1)")).toBeNull();
  expect(normalizeWorkbenchUrl("http://runtime.example.test/", true)).toBeNull();
});

test("Workbench Session deep-link 只接受不透明 Provider id", () => {
  const base = "https://runtime.example.test/";
  expect(workbenchSessionUrl(base, "conv_abc-123.test~x")).toBe(`${base}c/conv_abc-123.test~x`);
  expect(workbenchSessionUrl(base, "../settings")).toBe(base);
  expect(workbenchSessionUrl(base, "conv_1?token=secret")).toBe(base);
  expect(workbenchSessionUrl(base, "https://evil.example/c/1")).toBe(base);
});

function event(seq: number, type: string, payload: Record<string, unknown>): AgentEvent {
  return { event_id: `ev_${seq}`, seq, run_id: "run_1", session_id: "sess_1",
    type, created_at: 1, terminal: false, payload };
}

test("Agent reducer 保真投影 approval 与 clarify", () => {
  const approval = reduceEvent(emptyAgentTurn("run_1"), event(1, "approval.requested", {
    approval_id: "ap_1", description: "Run command", command: "oc cron create daily-report",
    pattern_keys: ["oc cron *"], risk_level: "business-write",
    choices: ["once", "session", "always", "deny"],
  }));
  expect(approval.approval).toMatchObject({ id: "ap_1", risk: "business-write" });
  const clarify = reduceEvent(approval, event(2, "clarify.requested", {
    clarify_id: "cq_1", question: "使用哪个时区？",
    choices_offered: ["Asia/Shanghai", "UTC"], input_mode: "single",
  }));
  expect(clarify.clarify).toEqual({ id: "cq_1", question: "使用哪个时区？",
    choices: ["Asia/Shanghai", "UTC"], inputMode: "single" });
});

test("Agent reducer 保留结构化参数、标题和 usage", () => {
  let state = reduceEvent(emptyAgentTurn("run_1"), event(1, "tool.started", {
    tool_call_id: "tool_1", name: "cron_create",
    arguments: { schedule: "0 9 * * *", timezone: "Asia/Shanghai" },
  }));
  state = reduceEvent(state, event(2, "title.updated", { title: "创建日报 Cron" }));
  state = reduceEvent(state, event(3, "usage.final", { input_tokens: 120,
    output_tokens: 45, total_tokens: 165 }));
  expect(state.tools[0]?.args).toContain("Asia/Shanghai");
  expect(state.title).toBe("创建日报 Cron");
  expect(state.usage).toMatchObject({ totalTokens: 165, final: true });
});

test("UI Action 对未知 ID 和畸形参数 fail-closed", () => {
  expect(parseUiActionCall({ id: "ui.arbitrary", params: {} })).toBeNull();
  expect(parseUiActionCall({ id: "ui.navigate", params: { view: 42 } })).toBeNull();
  expect(parseUiActionCall({ id: "ui.navigate", params: { view: "cron" } })).toEqual({
    id: "ui.navigate", params: { view: "cron" },
  });
});
