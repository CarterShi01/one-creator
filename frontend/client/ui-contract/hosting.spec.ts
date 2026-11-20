import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import type { HostingState } from "../../workspace/src/platform/hosting";
import type { NativeApiRequest } from "../src/native";
import {
  mockDispatchApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM9AgentApi, mockProbeApi,
  mockReportedAutomationApi,
} from "../../web/ui-contract/fixtures";

/**
 * 自动化 › 执行 › 这台电脑: hosting Agents here is one button in the
 * application. The native host is scripted; what is pinned is what the person
 * sees and that the page never handles a path, a code or a credential.
 */

interface Script {
  readonly available?: boolean;
  readonly registered?: boolean;
  /** The code the native host answers `enable` with instead of turning on. */
  readonly enableFails?: string;
}

const shot = (page: Page, name: string) => page.screenshot({ path: join("output", "hosting", `${name}.png`), fullPage: true });

async function hostedClient(page: Page, script: Script = {}) {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
  await mockReportedAutomationApi(page); await mockM9AgentApi(page); await mockDispatchApi(page);
  await page.addInitScript((options: Script) => {
    const available = options.available !== false;
    let value: HostingState = {
      available, reason: available ? null : "not_bundled", phase: available ? "off" : "unavailable",
      enabled: Boolean(options.registered), running: false, machineLabel: "Ada 的笔记本",
      projects: {}, allowedAgents: [], fullAccess: false, concurrency: 1, holds: [], tasksToday: 0, taskLimit: 8,
      agents: null, engineReady: null, error: null,
    };
    const listeners = new Set<(value: HostingState) => void>();
    const calls: { action: string; input?: unknown }[] = [];
    const emit = () => { for (const listener of listeners) listener(value); return value; };
    const done = (action: string, change: Partial<HostingState>, input?: unknown) => {
      calls.push({ action, ...(input === undefined ? {} : { input }) });
      value = { ...value, ...change };
      return emit();
    };
    Object.assign(window, {
      hostingFixture: { calls, set: (change: Partial<HostingState>) => { value = { ...value, ...change }; emit(); } },
      oc: {
        platform: "win32",
        api: { request: async (request: NativeApiRequest) => {
          const response = await fetch(request.path, { method: request.method ?? "GET", headers: request.headers, body: request.body });
          return { status: response.status, headers: Object.fromEntries(response.headers), body: await response.text() };
        } },
        server: {
          invoke: async () => ({ mode: "join", endpoint: location.origin, phase: "ready", viewerOnly: true }),
          compatibility: async () => ({ compatible: true }), onState: () => () => {},
        },
        auth: { status: async () => ({ phase: "signed_in", origin: location.origin, account: "e2e" }), onChange: () => () => {} },
        openAccount: async () => {}, openMenu: async () => {}, openExternal: async () => ({ opened: true }),
        hosting: {
          state: async () => { calls.push({ action: "state" }); return value; },
          enable: async () => options.enableFails
            ? done("enable", { error: options.enableFails })
            : done("enable", { phase: "on", enabled: true, running: true, error: null }),
          disable: async () => done("disable", { phase: "off", running: false }),
          remove: async () => done("remove", { phase: "off", running: false, enabled: false, projects: {}, agents: null }),
          // The real host opens the system folder picker; the page only names the Project.
          addProject: async (project: string) => done("add-project", { projects: { ...value.projects, [project]: `C:\\Work\\${project}` } }, project),
          removeProject: async (project: string) => {
            const projects = { ...value.projects }; delete projects[project];
            return done("remove-project", { projects }, project);
          },
          configure: async (settings: { fullAccess?: boolean; concurrency?: number }) => done("configure", {
            ...(settings.fullAccess === undefined ? {} : { fullAccess: settings.fullAccess }),
            ...(settings.concurrency === undefined ? {} : { concurrency: settings.concurrency }),
          }, settings),
          detectAgents: async () => done("detect-agents", { engineReady: true, agents: [
            { id: "claude", label: "Claude Code", state: "ready", allowed: true },
            { id: "codex", label: "Codex", state: "needs-auth", allowed: true },
            { id: "cursor", label: "Cursor", state: "binary-missing", allowed: true },
          ] }),
          observe: (listener: (value: HostingState) => void) => { listeners.add(listener); return () => listeners.delete(listener); },
        },
      },
    });
  }, script);
}

const calls = (page: Page) => page.evaluate(() => (window as unknown as { hostingFixture: { calls: { action: string; input?: unknown }[] } }).hostingFixture.calls);
const RUNNING = "/cockpit?v=automation&automation_view=running";

test("hosting is one button: on, folders from the system picker, Agents checked, off", async ({ page }) => {
  await hostedClient(page);
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await expect(panel.getByRole("heading", { level: 2, name: "这台电脑" })).toBeVisible();
  await expect(panel.locator("#hosting-phase")).toHaveText("未开启");
  await expect(panel).toContainText("不需要安装别的东西");
  // Nothing to install, download, paste or type before turning it on.
  await expect(panel.locator("code, pre, input")).toHaveCount(0);
  await expect(panel).not.toContainText(/curl|安装码|下载|oc-autopilot/);
  await shot(page, "1-off");

  await panel.locator("#hosting-enable").click();
  await expect(panel.locator("#hosting-phase")).toHaveText("托管中");
  await expect(panel).toContainText("正在等待「自动驾驶」任务");
  await expect(panel).toContainText("关掉窗口后 OC 会留在后台继续托管");
  // Without a folder nothing is taken, and the page says so.
  await expect(panel.locator(".oc-hosting__hint")).toContainText("现在不会领取任何任务");

  await panel.locator("#hosting-project").selectOption("algorithm_practice");
  await panel.locator("#hosting-add-project").click();
  await expect(panel.locator(".oc-hosting__projects li")).toHaveCount(1);
  await expect(panel.locator(".oc-hosting__projects li")).toContainText("algorithm_practice");
  // A mapped Project is no longer offered again.
  await expect(panel.locator('#hosting-project option[value="algorithm_practice"]')).toHaveCount(0);

  await panel.locator("#hosting-detect").click();
  const agents = panel.locator(".oc-hosting__agents li");
  await expect(agents).toHaveCount(2);
  await expect(agents.nth(0)).toContainText("Claude Code");
  await expect(agents.nth(0)).toContainText("就绪");
  await expect(agents.nth(1)).toContainText("需要登录");
  await expect(panel.locator(".oc-hosting__agents")).not.toContainText("Cursor");
  await shot(page, "2-on");

  // Full access is a deliberate, explained choice.
  await panel.getByText("更多设置").click();
  await panel.locator("#hosting-full-access").click();
  await expect(panel.getByRole("alert")).toContainText("只建议在专用的虚拟机或容器里使用");
  await panel.getByRole("button", { name: "我明白，开启" }).click();
  await expect(panel).toContainText("完全放权已开启");

  await panel.locator("#hosting-disable").click();
  await expect(panel.locator("#hosting-phase")).toHaveText("未开启");
  // Still registered: its folders stay, and it can be removed from the OC.
  await expect(panel.locator(".oc-hosting__projects li")).toHaveCount(1);
  await expect(panel.locator("#hosting-remove")).toBeVisible();

  const done = await calls(page);
  expect(done.filter((call) => call.action !== "state").map((call) => call.action)).toEqual(
    ["enable", "add-project", "detect-agents", "configure", "disable"]);
  // The page names a Project and nothing else: no path, code or credential crosses the bridge.
  expect(done.find((call) => call.action === "add-project")?.input).toBe("algorithm_practice");
  expect(JSON.stringify(done)).not.toMatch(/token|bootstrap|\\\\|\//);
});

test("removing this computer asks first and withdraws it from the OC", async ({ page }) => {
  await hostedClient(page, { registered: true });
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await panel.locator("#hosting-remove").click();
  expect((await calls(page)).some((call) => call.action === "remove")).toBe(false);
  await panel.getByRole("button", { name: "确认移除并吊销这台电脑的托管凭据" }).click();
  await expect(panel.locator("#hosting-remove")).toHaveCount(0);
  await expect(panel).toContainText("第一次开启时，这台电脑会登记到你的 OC");
  expect((await calls(page)).some((call) => call.action === "remove")).toBe(true);
});

for (const [code, words] of [
  ["not_connected", "请先连接一个 OC"],
  ["registration_refused", "OC 没有为这台电脑签发托管凭据"],
  ["keeps_stopping", "已不再自动重启"],
] as const) {
  test(`a hosting failure (${code}) is said in plain words and nothing is shown as on`, async ({ page }) => {
    await hostedClient(page, { enableFails: code });
    await page.goto(RUNNING);
    const panel = page.locator(".oc-hosting");
    await panel.locator("#hosting-enable").click();
    await expect(panel.getByRole("alert")).toContainText(words);
    await expect(panel.locator("#hosting-phase")).toHaveText("未开启");
    await expect(panel.locator("#hosting-enable")).toBeEnabled();
  });
}

test("a build that cannot host here says so and still offers the command for a computer without a desktop", async ({ page }) => {
  await hostedClient(page, { available: false });
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await expect(panel.locator("#hosting-phase")).toHaveText("不可用");
  await expect(panel).toContainText("还不能托管 Agent");
  await expect(panel.locator("#hosting-enable")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "＋ 添加没有桌面的电脑" })).toBeVisible();
});

test("what the native host announces is shown without a reload", async ({ page }) => {
  await hostedClient(page, { registered: true });
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await page.evaluate(() => (window as unknown as { hostingFixture: { set(change: object): void } }).hostingFixture.set({
    phase: "on", running: true, tasksToday: 2,
    holds: [{ task: "work://task/7", title: "整理发布说明", agent: "claude", round: 3, restarts: 1 }],
  }));
  await expect(panel).toContainText("正在做 1 个任务");
  await expect(panel.locator(".oc-hosting__tasks li")).toContainText("整理发布说明 · claude · 第 3 轮 · 重来 1 次");
  await expect(panel).toContainText("今天已开始 2/8 个");
  await page.evaluate(() => (window as unknown as { hostingFixture: { set(change: object): void } }).hostingFixture.set({
    phase: "error", running: false, error: "keeps_stopping", holds: [],
  }));
  await expect(panel.locator("#hosting-phase")).toHaveText("需要处理");
  await expect(panel.getByRole("alert")).toContainText("已不再自动重启");
});
