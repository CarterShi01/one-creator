import { expect, test } from "@playwright/test";
import { parseUiActionCall } from "../../contract/ui-action.js";
import { emptyAssistantTurn, reduceAssistantEvent } from "../src/assistant/state.js";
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

test("UI Action 对未知 ID 和畸形参数 fail-closed", () => {
  expect(parseUiActionCall({ id: "ui.arbitrary", params: {} })).toBeNull();
  expect(parseUiActionCall({ id: "ui.navigate", params: { view: 42 } })).toBeNull();
  expect(parseUiActionCall({ id: "ui.navigate", params: { view: "cron" } })).toEqual({
    id: "ui.navigate", params: { view: "cron" },
  });
});

test("Resident event reducer 按稳定 event id 忽略重放帧", () => {
  const event = { event: "message.delta", event_id: "run-1:1", delta: "一次" };
  const once = reduceAssistantEvent(emptyAssistantTurn("run-1", "session-1"), event);
  const replayed = reduceAssistantEvent(once, event);
  expect(replayed.text).toBe("一次");
  expect(replayed.lastEventId).toBe("run-1:1");
});

test("Resident tool trace 保留 OC 阶段、稳定 call id、参数结果和大小", () => {
  let state = reduceAssistantEvent(emptyAssistantTurn("run-1", "session-1"), {
    event: "tool.started", event_id: "run-1:1", tool_call_id: "call-1",
    tool: "mcp_oc_app_contexture_open", arguments: { ref: "goal" },
    arguments_chars: 14,
  });
  state = reduceAssistantEvent(state, {
    event: "tool.completed", event_id: "run-1:2", tool_call_id: "call-1",
    tool: "mcp_oc_app_contexture_open", output: { skills: [] }, output_chars: 13,
    output_truncated: false,
  });

  expect(state.tools).toHaveLength(1);
  expect(state.tools[0]).toMatchObject({
    id: "call-1", stage: "open", status: "done",
    argsChars: 14, outputChars: 13, outputTruncated: false,
  });
  expect(state.tools[0].args).toContain('"ref": "goal"');
  expect(state.tools[0].output).toContain('"skills": []');
});
