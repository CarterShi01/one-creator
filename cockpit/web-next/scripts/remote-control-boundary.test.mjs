import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = async (path) => readFile(new URL(path.startsWith("src/surfaces/")
  ? `../../workspace/${path}` : `../${path}`, import.meta.url), "utf8");

test("mobile execution messages keep chat and expose only the validated human-wait site", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  assert.match(messages, /ref: message\.ref/);
  assert.match(messages, /messageQueries\.list\("open"\)/);
  assert.match(messages, /messageApi\.(read|snooze|acknowledge)/);
  assert.match(messages, /去聊天/);
  assert.doesNotMatch(messages, /查看完整页面/);
  assert.match(messages, /import \{ messageExecutionHref \}/);
  assert.match(messages, /const executionHref = messageExecutionHref\(message\)/);
  assert.match(messages, /executionHref \? <a href=\{executionHref\}>进入执行现场<\/a> : null/);
  assert.doesNotMatch(messages, /href=\{message\./);
});

test("desktop passes an opaque Message ref to the current chat without resolving a site", async () => {
  const today = await source("src/surfaces/today/today-surface.tsx");
  assert.match(today, /providerObservationHref\(selected\.message\.ref\)/);
  assert.doesNotMatch(today, /startsWith\("session:\/\/"\)/);
  assert.doesNotMatch(today, /去现场|去任务\/检查配置/);
  assert.match(today, /去聊天/);
});

test("mobile product displays external providers without sending private messages", async () => {
  const entry = await source("src/mobile-next/MobileNextApplication.tsx");
  assert.match(entry, /ProviderSurface/);
  assert.doesNotMatch(entry, /MobileResidentChatSurface|assistantApi|streamAssistantEvents/);
  const provider = await source("src/surfaces/agent/provider-surface.tsx");
  assert.match(provider, /residentApi/);
  assert.doesNotMatch(provider, /context_ref|assistantApi|\/assistant\/turns/);
});

test("mobile and desktop create the same Omnigent project Session", async () => {
  const mobile = await source("src/mobile-next/MobileSessionLauncher.tsx");
  const desktop = await source("src/surfaces/workbench/center-surface.tsx");
  assert.match(mobile, /runtimeApi\.startProjectSession/);
  assert.match(desktop, /runtimeApi\.startProjectSession/);
  assert.match(mobile, /ref: receipt\.site_ref/);
  assert.match(mobile, /session:\/\/omnigent\/\$\{session\.ref\}/);
  assert.match(mobile, /kind: "session"/);
  assert.doesNotMatch(mobile, /automationApi|runtimeApi\.runner/);
});

test("mobile Messages shares Web Push authority and requests a mobile return path", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  const setup = await source("src/surfaces/today/notification-setup.tsx");
  assert.match(messages, /NotificationSetup targetPath="\/m"/);
  assert.match(setup, /notificationsApi\.subscribe/);
  assert.match(setup, /target_path: targetPath/);
});
