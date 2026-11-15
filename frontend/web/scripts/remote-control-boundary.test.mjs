import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = async (path) => readFile(new URL(path.startsWith("src/surfaces/")
  ? `../../workspace/${path}` : `../${path}`, import.meta.url), "utf8");

test("mobile dispatch messages act on the Message itself and link only to the validated Task detail", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  // The phone has no chat to carry a Message into; it must not offer a control that goes nowhere.
  assert.doesNotMatch(messages, /去聊天|继续对话/);
  assert.match(messages, /messageQueries\.list\("open"\)/);
  assert.match(messages, /messageApi\.(read|snooze|acknowledge)/);
  assert.doesNotMatch(messages, /查看完整页面/);
  assert.match(messages, /import \{ messageTaskLink \}/);
  assert.match(messages, /const taskLink = messageTaskLink\(message\)/);
  assert.match(messages, /taskLink \? <a className="oc-mobile-next__primary" href=\{taskLink\.href\}>/);
  assert.doesNotMatch(messages, /进入执行现场|session:\/\//);
  assert.doesNotMatch(messages, /href=\{message\./);
});

test("desktop messages link only to where the matter is settled and never resolve a session", async () => {
  const messages = await source("src/surfaces/automation/messages-surface.tsx");
  assert.match(messages, /const target = messageTarget\(message\)/);
  assert.doesNotMatch(messages, /startsWith\("session:\/\/"\)|session:\/\//);
  assert.doesNotMatch(messages, /去现场|去任务\/检查配置|去聊天/);
  assert.doesNotMatch(messages, /href=\{message\./);
});

test("mobile product displays external providers without sending private messages", async () => {
  const entry = await source("src/mobile-next/MobileNextApplication.tsx");
  assert.match(entry, /ProviderSurface/);
  assert.doesNotMatch(entry, /MobileResidentChatSurface|assistantApi|streamAssistantEvents/);
  const provider = await source("src/surfaces/agent/provider-surface.tsx");
  assert.match(provider, /residentApi/);
  assert.doesNotMatch(provider, /context_ref|assistantApi|\/assistant\/turns/);
});

test("mobile work shows held Tasks and starts no Agent session", async () => {
  const work = await source("src/mobile-next/MobileWorkSurface.tsx");
  assert.match(work, /mobileNextQueries\.work\(\)/);
  assert.match(work, /taskDetailHref/);
  assert.doesNotMatch(work, /SessionLauncher|startProjectSession|runtimeApi|session:\/\//);
});

test("mobile Messages shares Web Push authority and requests a mobile return path", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  const setup = await source("src/surfaces/automation/notification-setup.tsx");
  assert.match(messages, /NotificationSetup targetPath="\/m"/);
  assert.match(setup, /notificationsApi\.subscribe/);
  assert.match(setup, /target_path: targetPath/);
});
