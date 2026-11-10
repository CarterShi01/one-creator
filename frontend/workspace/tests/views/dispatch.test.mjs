import assert from "node:assert/strict";
import test from "node:test";

import {
  agentSetupInstruction, answerLease, controlLease, dispatchOverview, pingAgent, reachabilityLabel,
  setDispatchPause, taskDetailHref, taskFromRef, taskLease,
} from "../../src/query/views/dispatch.ts";
import { messageTaskLink } from "../../src/surfaces/today/message-task.ts";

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
  await taskLease(reader, "one-creator", "12");
  await setDispatchPause(reader, { paused: true });
  await setDispatchPause(reader, { paused: false, project: "one-creator", note: "  release freeze " });
  await pingAgent(reader, "agent-key-1");
  await controlLease(reader, "one-creator", "12", "steer", { note: "focus on tests", expectedControlRevision: 3 });
  await controlLease(reader, "one-creator", "12", "stop");
  await answerLease(reader, "one-creator", "12", " yes ", "q-1");
  assert.deepEqual(calls, [
    { method: "GET", path: "/v1/work/dispatch" },
    { method: "GET", path: "/v1/work/dispatch?project=one-creator" },
    { method: "GET", path: "/v1/work/lease?project=one-creator&task_id=12&limit=100" },
    { method: "POST", path: "/v1/work/dispatch/pause", body: { paused: true } },
    { method: "POST", path: "/v1/work/dispatch/pause", body: { paused: false, project: "one-creator", note: "release freeze" } },
    { method: "POST", path: "/v1/work/agents/ping", body: { agent_key: "agent-key-1" } },
    { method: "POST", path: "/v1/work/lease/control", body: { project: "one-creator", task_id: "12", action: "steer", note: "focus on tests", expected_control_revision: 3 } },
    { method: "POST", path: "/v1/work/lease/control", body: { project: "one-creator", task_id: "12", action: "stop" } },
    { method: "POST", path: "/v1/work/lease/answer", body: { project: "one-creator", task_id: "12", answer: "yes", question_id: "q-1" } },
  ]);
});

test("malformed dispatch commands fail before reaching OC", async () => {
  const { calls, reader } = recorder();
  assert.throws(() => setDispatchPause(reader, { paused: "true" }));
  assert.throws(() => controlLease(reader, "one-creator", "12", "steer", { note: "  " }));
  assert.throws(() => controlLease(reader, "one-creator", "12", "takeover"));
  assert.throws(() => answerLease(reader, "one-creator", "12", " "));
  assert.throws(() => taskLease(reader, "../etc", "12"));
  assert.deepEqual(calls, []);
});

test("a missing lease read is not-found, never an empty Task", async () => {
  const reader = { get: async () => null, post: async () => null, account: async () => ({}) };
  await assert.rejects(taskLease(reader, "one-creator", "12"), (error) => error.status === 404);
});

test("Task refs, links and reachability labels", () => {
  assert.deepEqual(taskFromRef("kanban://one-creator/_work/42"), { project: "one-creator", taskId: "42" });
  assert.equal(taskFromRef("kanban://one-creator/42"), null);
  assert.equal(taskDetailHref("one-creator", "42"),
    "/cockpit?v=map&kind=projects&obj=project%3Aone-creator&ptab=work&work_view=dag&task=42&sel=42");
  assert.equal(reachabilityLabel("on_call", null), "随叫随到");
  assert.equal(reachabilityLabel("periodic", 30), "每 30 分钟查看一次");
  assert.equal(reachabilityLabel("needs_reminder", 180), "需要你提醒");
});

test("the setup instruction points at the selected OC's /setup and carries no managed commands", () => {
  const setup = agentSetupInstruction("https://selected.example.test");
  assert.equal(setup.setupUrl, "https://selected.example.test/setup");
  assert.match(setup.instruction, /https:\/\/selected\.example\.test\/api\/setup/);
  assert.doesNotMatch(setup.instruction, /--managed|oc agent|Host/);
  assert.equal(agentSetupInstruction("http://evil.example.test"), null);
  assert.equal(agentSetupInstruction(""), null);
});

test("a waiting lease Message links to its Task detail", () => {
  const message = {
    producer_id: "work.dispatch", message_type: "work.lease.waiting", state: "open",
    subject_refs: ["project://one-creator", "kanban://one-creator/_work/42", "task://lease/lease-1"],
  };
  assert.deepEqual(messageTaskLink(message), {
    href: taskDetailHref("one-creator", "42"), label: "去回答问题",
  });
  assert.equal(messageTaskLink({ ...message, producer_id: "automation.other" }), null);
  assert.equal(messageTaskLink({ ...message, subject_refs: ["project://one-creator"] }), null);
  assert.equal(messageTaskLink({ ...message, message_type: "work.lease.completed" }).label, "查看 Task");
});
