import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = async (path) => readFile(new URL(`../${path}`, import.meta.url), "utf8");

test("mobile execution messages enter chat and never expose a Workbench shortcut", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  assert.match(messages, /message:\/\/founder-signal\//);
  assert.match(messages, /处理这条消息/);
  assert.doesNotMatch(messages, /查看完整页面/);
  assert.doesNotMatch(messages, /<a\s/);
});

test("desktop messages distinguish a real Session site from Task configuration", async () => {
  const today = await source("src/surfaces/today/today-surface.tsx");
  assert.match(today, /ref\.startsWith\("session:\/\/"\)/);
  assert.match(today, /去现场/);
  assert.match(today, /去任务\/检查配置/);
  assert.match(today, /去聊天/);
});

test("mobile chat sends the server-resolved context on starts and active-run messages", async () => {
  const chat = await source("src/mobile-next/MobileResidentChatSurface.tsx");
  assert.match(chat, /assistantApi\.start\(message, sessionId \|\| undefined, contextRef\)/);
  assert.match(chat, /assistantApi\.message\(turn\.runId, message, "queue", contextRef\)/);
  assert.match(chat, /if \(pending\?\.ref\) \{ setActiveContext\(pending\.ref\); clearPending\(\); \}/);
  assert.match(chat, /if \(terminal\(String\(latest\.status\)\)\)[\s\S]*setActiveContext\(""\)/);
});
