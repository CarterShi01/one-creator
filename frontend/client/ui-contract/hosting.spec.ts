import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import type { HostingState } from "../../workspace/src/platform/hosting";
import type { NativeApiRequest } from "../src/native";
import {
  mockDispatchApi, mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM9AgentApi, mockProbeApi,
  mockReportedAutomationApi,
} from "../../web/ui-contract/fixtures";

/**
 * 自动化 › 执行 › 这台电脑 (design 5.5): hosting Agents here is one button and
 * two steps in the same block. The native host is scripted; what is pinned is
 * what the person sees and that the page never handles a path, a code or a
 * credential.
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
      enabled: Boolean(options.registered), running: false, status: null, degradedReason: null, machineLabel: "Ada 的笔记本",
      projects: {}, allowedAgents: [], confirm: "project-files", autostart: false, concurrency: 1, holds: [], tasksToday: 0, taskLimit: 8,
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
        copyText: async () => {},
        hosting: {
          state: async () => { calls.push({ action: "state" }); return value; },
          enable: async () => options.enableFails
            ? done("enable", { error: options.enableFails })
            : done("enable", { phase: "on", enabled: true, running: true, status: "ready", error: null }),
          disable: async () => done("disable", { phase: "off", running: false, status: null }),
          remove: async () => done("remove", { phase: "off", running: false, enabled: false, projects: {}, agents: null }),
          // The real host opens the system folder picker; the page only names the Project.
          addProject: async (project: string) => done("add-project", { projects: { ...value.projects, [project]: `C:\\Work\\${project}` } }, project),
          removeProject: async (project: string) => {
            const projects = { ...value.projects }; delete projects[project];
            return done("remove-project", { projects }, project);
          },
          configure: async (settings: Partial<Pick<HostingState, "confirm" | "concurrency" | "autostart">>) => done("configure", settings, settings),
          detectAgents: async () => done("detect-agents", { engineReady: true, agents: [
            { id: "claude", label: "Claude Code", state: "ready", allowed: true, installHint: "npm install -g @anthropic-ai/claude-code", loginHint: "claude /login", checkedAt: "2026-11-24T09:00:00Z" },
            { id: "codex", label: "Codex", state: "needs-auth", allowed: true, installHint: "npm install -g @openai/codex", loginHint: "codex login", checkedAt: "2026-11-24T09:00:00Z" },
            { id: "opencode", label: "OpenCode", state: "not-installed", allowed: true, installHint: "npm install -g opencode-ai", loginHint: "opencode auth login", checkedAt: "2026-11-24T09:00:00Z" },
          ] }),
          openLogin: async (agent: string) => done("open-login", {}, agent),
          observe: (listener: (value: HostingState) => void) => { listeners.add(listener); return () => listeners.delete(listener); },
        },
      },
    });
  }, script);
}

const calls = (page: Page) => page.evaluate(() => (window as unknown as { hostingFixture: { calls: { action: string; input?: unknown }[] } }).hostingFixture.calls);
const setState = (page: Page, change: object) => page.evaluate((value) => (window as unknown as { hostingFixture: { set(change: object): void } }).hostingFixture.set(value), change);
const RUNNING = "/cockpit?v=automation&automation_view=running";

test("hosting is one button, then two steps in place: Agents checked at once, folders from the system picker", async ({ page }) => {
  await hostedClient(page);
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await expect(panel.getByRole("heading", { level: 2, name: "这台电脑" })).toBeVisible();
  await expect(panel.locator("#hosting-phase")).toHaveText("未开启");
  await expect(panel).toContainText("不需要安装别的东西");
  // Nothing to install, download, paste or type before turning it on.
  await expect(panel.locator("code, pre, input")).toHaveCount(0);
  await expect(panel).not.toContainText(/curl|安装码|下载|oc-hosting|自动驾驶/);
  await shot(page, "1-off");

  await panel.locator("#hosting-enable").click();
  // The Agents are read at once; nobody presses "check".
  const agents = panel.locator(".oc-hosting__agents li");
  await expect(agents).toHaveCount(3);
  await expect(agents.nth(0)).toContainText("就绪");
  await expect(agents.nth(1).getByRole("button", { name: "打开终端登录" })).toBeVisible();
  await expect(agents.nth(2).getByRole("button", { name: "复制安装命令" })).toBeVisible();
  // Without a folder it cannot start, and the page says why.
  const finish = panel.getByRole("button", { name: "完成，自动继续托管" });
  await expect(finish).toBeDisabled();
  await expect(panel).toContainText("还没有选项目文件夹");
  await agents.nth(1).getByRole("button", { name: "打开终端登录" }).click();
  await panel.locator("#hosting-project").selectOption("algorithm_practice");
  await panel.locator("#hosting-add-project").click();
  await expect(panel.locator(".oc-hosting__projects li")).toContainText("algorithm_practice");
  await expect(panel.locator('#hosting-project option[value="algorithm_practice"]')).toHaveCount(0);
  await shot(page, "2-steps");
  await finish.click();

  await expect(panel.locator("#hosting-phase")).toHaveText("托管中");
  await expect(panel).toContainText("1 个 Agent 就绪 · 正在做 0 个任务 · 今天已做 0 个");
  await expect(panel).toContainText("关掉窗口后 OC 会留在后台继续托管");
  await shot(page, "3-on");

  // Settings: three confirm levels; 都不问 carries its warning.
  await panel.getByText("设置", { exact: true }).click();
  await expect(panel.getByRole("radio", { name: /改项目里的文件不问，其余问我/ })).toBeChecked();
  await panel.getByRole("radio", { name: "都不问" }).check();
  await expect(panel.getByRole("alert")).toContainText("只建议在专用的虚拟机里用");
  await expect(panel.getByRole("checkbox", { name: "开机后自动托管" })).toBeChecked();
  await panel.getByRole("checkbox", { name: "开机后自动托管" }).uncheck();

  await panel.locator("#hosting-disable").click();
  await expect(panel.locator("#hosting-phase")).toHaveText("未开启");

  const done = await calls(page);
  expect(done.filter((call) => call.action !== "state").map((call) => call.action)).toEqual(
    ["detect-agents", "open-login", "add-project", "enable", "configure", "configure", "configure", "disable"]);
  expect(done.filter((call) => call.action === "configure").map((call) => call.input)).toEqual([
    { autostart: true }, { confirm: "never" }, { autostart: false },
  ]);
  // The page names a Project or an Agent and nothing else: no path, code or credential crosses the bridge.
  expect(done.find((call) => call.action === "add-project")?.input).toBe("algorithm_practice");
  expect(done.find((call) => call.action === "open-login")?.input).toBe("codex");
  expect(JSON.stringify(done)).not.toMatch(/token|bootstrap|\\\\|\//);
});

test("removing this computer asks first and withdraws it from the OC", async ({ page }) => {
  await hostedClient(page, { registered: true });
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await panel.getByText("设置", { exact: true }).click();
  await panel.locator("#hosting-remove").click();
  expect((await calls(page)).some((call) => call.action === "remove")).toBe(false);
  await panel.getByRole("button", { name: "确认移除" }).click();
  await expect(panel.locator("#hosting-remove")).toHaveCount(0);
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
    await panel.locator("#hosting-project").selectOption("algorithm_practice");
    await panel.locator("#hosting-add-project").click();
    await panel.getByRole("button", { name: "完成，自动继续托管" }).click();
    await expect(panel.getByRole("alert")).toContainText(words);
    await expect(panel.locator("#hosting-phase")).toHaveText("未开启");
  });
}

test("a build that cannot host here says so and offers a computer without a desktop", async ({ page }) => {
  await hostedClient(page, { available: false });
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await expect(panel.locator("#hosting-phase")).toHaveText("不可用");
  await expect(panel).toContainText("这个版本的 OC 在这台电脑的系统上还不能托管。");
  await expect(panel.locator("#hosting-enable")).toHaveCount(0);
  await panel.getByRole("button", { name: "添加没有桌面的电脑" }).click();
  await expect(page.getByRole("heading", { level: 3, name: "添加没有桌面的电脑" })).toBeVisible();
});

test("what the component reports is shown without a reload, each degraded state with its fix", async ({ page }) => {
  await hostedClient(page, { registered: true });
  await page.goto(RUNNING);
  const panel = page.locator(".oc-hosting");
  await setState(page, { phase: "on", running: true, status: "ready", tasksToday: 2,
    agents: [{ id: "claude", label: "Claude Code", state: "ready", allowed: true, installHint: "", loginHint: "", checkedAt: null }],
    holds: [{ task: "work://task/7", title: "整理发布说明", agent: "claude", round: 3, restarts: 1 }] });
  await expect(panel).toContainText("1 个 Agent 就绪 · 正在做 1 个任务 · 今天已做 2 个");
  await setState(page, { status: "degraded", degradedReason: "no-agent-ready",
    agents: [{ id: "codex", label: "Codex", state: "needs-auth", allowed: true, installHint: "", loginHint: "codex login", checkedAt: null }] });
  await expect(panel.locator("#hosting-phase")).toHaveText("需要处理");
  await expect(panel).toContainText("托管开着，但没有可用的 Agent。 Codex 需要登录。");
  await expect(panel.locator(".oc-hosting__line").getByRole("button", { name: "打开终端登录" })).toBeVisible();
  await setState(page, { degradedReason: "no-project-folder" });
  await panel.getByRole("button", { name: "添加项目文件夹" }).click();
  await expect(panel.locator("#hosting-add-project")).toBeVisible();
  await setState(page, { degradedReason: "oc-unreachable" });
  await expect(panel).toContainText("连不上你的 OC，正在重试。");
  await setState(page, { phase: "error", running: false, status: null, degradedReason: null, error: "keeps_stopping", holds: [] });
  await expect(panel.locator("#hosting-phase")).toHaveText("需要处理");
  await expect(panel.getByRole("alert")).toContainText("已不再自动重启");
});
