import assert from "node:assert/strict";
import test from "node:test";

import {
  agentSetupInstruction, answerLease, controlLease, dispatchOverview, reachabilityLabel,
  setDispatchPause, taskDetailHref, taskFromRef, taskLease, taskProjectLabel,
} from "../../src/query/views/dispatch.ts";
import { messageTaskLink } from "../../src/query/message-navigation.ts";

function recorder(answer = { ok: true }) {
  const calls = [];
  return {
    calls,
    reader: {
      get: async (path) => { calls.push({ method: "GET", path }); return answer; },
      post: async (path, body) => { calls.push({ method: "POST", path, body }); return answer; },
      account: async () => ({}),
    },
  };
}

test("dispatch reads and commands call only the lease routes", async () => {
  const { calls, reader } = recorder();
  await dispatchOverview(reader);
  await dispatchOverview(reader, "one-creator");
  await dispatchOverview(reader, "none");
  await taskLease(reader, "12");
  await setDispatchPause(reader, { paused: true });
  await setDispatchPause(reader, { paused: false, project: "one-creator", note: "  release freeze " });
  await controlLease(reader, "12", "steer", { note: "focus on tests", expectedControlRevision: 3 });
  await controlLease(reader, "12", "stop");
  await answerLease(reader, "12", " yes ", "q-1");
  assert.deepEqual(calls, [
    { method: "GET", path: "/v1/work/dispatch" },
    { method: "GET", path: "/v1/work/dispatch?project=one-creator" },
    { method: "GET", path: "/v1/work/dispatch?project=none" },
    { method: "GET", path: "/v1/work/lease?task_id=12&limit=100" },
    { method: "POST", path: "/v1/work/dispatch/pause", body: { paused: true } },
    { method: "POST", path: "/v1/work/dispatch/pause", body: { paused: false, project: "one-creator", note: "release freeze" } },
    { method: "POST", path: "/v1/work/lease/control", body: { task_id: "12", action: "steer", note: "focus on tests", expected_control_revision: 3 } },
    { method: "POST", path: "/v1/work/lease/control", body: { task_id: "12", action: "stop" } },
    { method: "POST", path: "/v1/work/lease/answer", body: { task_id: "12", answer: "yes", question_id: "q-1" } },
  ]);
});

test("malformed dispatch commands fail before reaching OC", async () => {
  const { calls, reader } = recorder();
  assert.throws(() => setDispatchPause(reader, { paused: "true" }));
  assert.throws(() => controlLease(reader, "12", "steer", { note: "  " }));
  assert.throws(() => controlLease(reader, "12", "takeover"));
  assert.throws(() => answerLease(reader, "12", " "));
  assert.throws(() => taskLease(reader, "../etc"));
  assert.throws(() => dispatchOverview(reader, "../etc"));
  assert.deepEqual(calls, []);
});

test("a missing lease read is not-found, never an empty Task", async () => {
  const reader = { get: async () => null, post: async () => null, account: async () => ({}) };
  await assert.rejects(taskLease(reader, "12"), (error) => error.status === 404);
});

test("Task refs, links and reachability labels", () => {
  assert.deepEqual(taskFromRef("work://task/42"), { taskId: "42" });
  // The retired project-scoped identity is no longer parsed (ADR 0156 clean cut).
  assert.equal(taskFromRef("kanban://one-creator/_work/42"), null);
  assert.equal(taskFromRef("work://task/42/context"), null);
  assert.equal(taskFromRef("work://task/../42"), null);
  assert.equal(taskDetailHref("42"), "/cockpit?v=work&work_view=dag&task=42&sel=42");
  assert.equal(taskDetailHref("42", "one-creator"), "/cockpit?v=work&work_view=dag&project=one-creator&task=42&sel=42");
  assert.equal(taskDetailHref("42", null), "/cockpit?v=work&work_view=dag&task=42&sel=42");
  assert.equal(taskProjectLabel(null), "无项目");
  assert.equal(taskProjectLabel("one-creator"), "one-creator");
  // Two cases only: an online OC Autopilot takes work by itself; any other Agent is told by its person.
  assert.equal(reachabilityLabel("on_call"), "自动领取 · 托管中");
  assert.equal(reachabilityLabel("needs_reminder"), "由你提醒");
});

test("the setup instruction points at the selected OC's /setup and carries no managed commands", () => {
  const setup = agentSetupInstruction("https://selected.example.test");
  assert.equal(setup.setupUrl, "https://selected.example.test/setup");
  assert.equal(setup.mcpUrl, "https://selected.example.test/mcp");
  assert.deepEqual(setup.commands.map((command) => [command.id, command.lines]), [
    ["claude", ["claude mcp add --transport http oc https://selected.example.test/mcp"]],
    ["codex", ["codex mcp add oc --url https://selected.example.test/mcp", "codex mcp login oc"]],
  ]);
  assert.match(setup.instruction, /https:\/\/selected\.example\.test\/mcp/);
  assert.match(setup.instruction, /https:\/\/selected\.example\.test\/setup/);
  assert.match(setup.instruction, /work\/claim\/register-agent/);
  assert.doesNotMatch(setup.instruction, /\/api\/setup/);
  // Connecting says nothing about waking, scheduling or a control channel.
  assert.doesNotMatch(setup.instruction, /--managed|oc agent|Host|唤醒|定时任务|钩子|next-task/);
  assert.equal(agentSetupInstruction("http://evil.example.test"), null);
  assert.equal(agentSetupInstruction(""), null);
});

test("a waiting lease Message links to its Task detail", () => {
  const message = {
    producer_id: "work.dispatch", message_type: "work.lease.waiting", state: "open",
    subject_refs: ["project://one-creator", "work://task/42", "task://lease/lease-1"],
  };
  assert.deepEqual(messageTaskLink(message), {
    href: "/cockpit?v=work&work_view=dag&task=42&sel=42", label: "去回答问题",
  });
  assert.equal(messageTaskLink({ ...message, subject_refs: ["kanban://one-creator/_work/42"] }), null);
  assert.equal(messageTaskLink({ ...message, producer_id: "automation.other" }), null);
  assert.equal(messageTaskLink({ ...message, subject_refs: ["project://one-creator"] }), null);
  assert.equal(messageTaskLink({ ...message, message_type: "work.lease.completed" }).label, "查看 Task");
});
