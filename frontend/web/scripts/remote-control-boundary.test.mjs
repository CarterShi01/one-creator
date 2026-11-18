import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = async (path) => readFile(new URL(path.startsWith("src/surfaces/") || path.startsWith("src/query/")
  ? `../../workspace/${path}` : `../${path}`, import.meta.url), "utf8");

test("mobile dispatch messages act on the Message itself and link only to the validated Task detail", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  // The phone has no chat to carry a Message into; it must not offer a control that goes nowhere.
  assert.doesNotMatch(messages, /去聊天|继续对话/);
  assert.match(messages, /hubQueries\.attention\(\)/);
  assert.match(messages, /messageDispositionMutation\(\)/);
  assert.doesNotMatch(messages, /查看完整页面/);
  assert.match(messages, /import \{ messageTaskLink \}/);
  assert.match(messages, /const taskLink = messageTaskLink\(message, mobileTaskHref\)/);
  assert.match(messages, /href=\{taskLink\.href\}/);
  assert.match(messages, /navigateMobileHref\(taskLink\.href\)/);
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

test("mobile product displays external Agent observations without sending private messages", async () => {
  const entry = await source("src/mobile-next/MobileNextApplication.tsx");
  assert.match(entry, /MobileAgentSurface/);
  assert.doesNotMatch(entry, /MobileResidentChatSurface|assistantApi|streamAssistantEvents/);
  const agent = await source("src/mobile-next/MobileAgentSurface.tsx");
  assert.match(agent, /residentApi\.connections/);
  assert.doesNotMatch(agent, /context_ref|assistantApi|\/assistant\/turns/);
});

test("mobile work shows held Tasks and starts no Agent session", async () => {
  const work = await source("src/mobile-next/MobileWorkSurface.tsx");
  assert.match(work, /mobileNextQueries\.work\(\)/);
  assert.match(work, /mobileTaskHref/);
  assert.match(work, /MobileTaskDetail/);
  assert.doesNotMatch(work, /SessionLauncher|startProjectSession|runtimeApi|session:\/\//);
});

test("mobile Messages shares Web Push authority and requests a mobile return path", async () => {
  const messages = await source("src/mobile-next/MobileMessagesSurface.tsx");
  const mobileNotifications = await source("src/mobile-next/MobileNotifications.tsx");
  const settings = await source("src/query/notification-settings.ts");
  assert.match(messages, /<MobileNotifications \/>/);
  assert.match(mobileNotifications, /useBrowserNotificationSettings\("\/m"\)/);
  assert.match(settings, /notificationsApi\.subscribe/);
  assert.match(settings, /targetPath/);
});
