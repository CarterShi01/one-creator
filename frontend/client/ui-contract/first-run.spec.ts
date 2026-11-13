import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";

/**
 * The client's first run, against a scripted native host (`window.oc`).
 *
 * The real host is covered by the Electron journeys in `host/ui-tests`; this
 * contract pins what the person sees: sign in, choose one of two circles, hand
 * one sentence to an Agent, and land on Agent › 连接 once the Agent is there.
 */

interface HostScript {
  /** The OC already exists and this computer is signed in. */
  readonly ready?: boolean;
  /** The official account entry cannot be opened. */
  readonly accountUnavailable?: boolean;
  /** Agents the OC already knows before anything is connected in this visit. */
  readonly agents?: number;
}

const shot = (page: Page, name: string) => page.screenshot({ path: join("output", "first-run", `${name}.png`), fullPage: true });

async function scriptedHost(page: Page, script: HostScript = {}) {
  await page.addInitScript((options: HostScript) => {
    const KEY = "oc.test.host";
    const initial = {
      state: options.ready
        ? { mode: "create", endpoint: "http://127.0.0.1:8787", phase: "ready", local: { installed: true } }
        : { mode: null, endpoint: null, phase: "unconfigured" },
      signedIn: Boolean(options.ready), ownerChecks: 0, agents: options.agents ?? 0,
      opened: [] as string[], accounts: 0, signIns: 0, actions: [] as string[],
    };
    const read = (): typeof initial => JSON.parse(window.sessionStorage.getItem(KEY) ?? "null") ?? initial;
    const write = (value: typeof initial) => { window.sessionStorage.setItem(KEY, JSON.stringify(value)); return value; };
    const update = (change: (value: typeof initial) => void) => { const value = read(); change(value); return write(value); };
    const authListeners = new Set<(state: unknown) => void>();
    const authState = () => {
      const { state, signedIn } = read();
      return { phase: signedIn ? "signed_in" : "signed_out", origin: state.endpoint, account: signedIn ? "ada@example.com" : null };
    };
    Object.assign(window, {
      ocTest: { read, connectAgent: () => update((value) => { value.agents += 1; }) },
      oc: {
        platform: "linux",
        api: {
          request: async ({ path }: { path: string }) => path === "/v1/account/hands"
            ? { status: 200, headers: {}, body: JSON.stringify({ hands: Array.from({ length: read().agents }, () => ({ kind: "oauth_mcp", revoked: false })) }) }
            : { status: 404, headers: {}, body: "{}" },
        },
        auth: {
          status: async () => authState(),
          signIn: async () => { update((value) => { value.signIns += 1; value.signedIn = true; }); authListeners.forEach((listener) => listener(authState())); return authState(); },
          cancel: async () => authState(),
          signOut: async () => { update((value) => { value.signedIn = false; }); return authState(); },
          onChange: (listener: (state: unknown) => void) => { authListeners.add(listener); return () => authListeners.delete(listener); },
        },
        server: {
          invoke: async (action: string, input: { endpoint?: string } = {}) => action === "doctor"
            ? { ...update((value) => { value.actions.push(action); }).state, doctor: { host_ready: true, checks: [] } } as never
            : update((value) => {
            value.actions.push(action);
            if (action === "create") {
              value.state = { mode: "create", endpoint: "http://127.0.0.1:8787", phase: "authorization-required", local: { installed: true },
                authorization: { verificationUrl: "https://home.example/account#claim=2222-3333" } } as never;
            }
            if (action === "owner-continue") {
              // The person accepts the claim in the browser between the first and the second check.
              value.ownerChecks += 1;
              if (value.ownerChecks > 1) value.state = { ...value.state, phase: "ready", authorization: null } as never;
            }
            if (action === "connect-view") value.state = { mode: "join", endpoint: input.endpoint ?? null, phase: "ready", viewerOnly: true } as never;
            if (action === "disconnect-view") { value.state = { mode: null, endpoint: null, phase: "unconfigured" } as never; value.signedIn = false; }
          }).state as never,
          compatibility: async () => ({ compatible: true, productVersion: "test" }),
          onState: () => () => {},
        },
        openAccount: async () => {
          if (options.accountUnavailable) throw new Error("此开发预览未配置官方账户入口。私有 OC 仍可使用。");
          update((value) => { value.accounts += 1; });
        },
        openExternal: async (url: string) => { update((value) => { value.opened.push(url); }); return { opened: true }; },
        openMenu: async () => {},
      },
    });
  }, script);
}

const host = (page: Page) => page.evaluate(() => (window as unknown as { ocTest: { read(): Record<string, unknown> } }).ocTest.read());

test("first run is three steps: sign in, two circles, one sentence for the first Agent", async ({ page }) => {
  await scriptedHost(page);
  await page.goto("/connect");

  // Step one: sign in. Nothing else can be chosen yet, and the data promise is stated.
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  await expect(page.getByRole("heading", { level: 1, name: "先登录你的 OC 账户" })).toBeVisible();
  await expect(page.locator(".oc-connection__main")).toContainText("都保存在你自己的电脑或服务器上");
  await expect(page.locator("#create-submit, #choose-join, #sign-in-continue")).toHaveCount(0);
  await expect(page.locator('.oc-connection__steps li[aria-current="step"]')).toHaveText(/登录/);
  await shot(page, "1-sign-in");
  await page.locator("#official-sign-in").click();
  await expect(page.locator("#official-sign-in-note")).toContainText("已在浏览器中打开登录页");
  expect((await host(page)).accounts).toBe(1);
  await page.locator("#sign-in-continue").click();

  // Step two: exactly two circles and no other control.
  const circles = page.locator(".oc-connection__ripple");
  await expect(circles).toHaveCount(2);
  await expect(circles.nth(0)).toContainText("本地启动");
  await expect(circles.nth(1)).toContainText("远程连接");
  await expect(page.locator(".oc-connection__main :is(input, pre, form, #management)")).toHaveCount(0);
  await expect(page.locator(".oc-connection__main button:visible")).toHaveCount(2);
  const boxes = await Promise.all([circles.nth(0).boundingBox(), circles.nth(1).boundingBox()]);
  for (const box of boxes) expect(Math.abs(box!.width - box!.height)).toBeLessThan(1);
  await shot(page, "2-choose");

  // Choosing 本地启动 chains the two browser confirmations without another click.
  await circles.nth(0).click();
  await expect(page.getByRole("heading", { level: 1, name: "连接你的第一个 Agent" })).toBeVisible({ timeout: 20_000 });
  const chained = await host(page);
  expect(chained.opened).toEqual(["https://home.example/account#claim=2222-3333"]);
  expect(chained.signIns).toBe(1);
  expect(chained.actions).toEqual(expect.arrayContaining(["doctor", "create", "owner-continue"]));

  // Step three: one sentence for every Agent, the Agents it works with, commands behind a disclosure.
  await expect(page.locator("#agent-prompt")).toContainText("http://127.0.0.1:8787/mcp");
  await expect(page.locator("#agent-prompt")).toContainText("http://127.0.0.1:8787/setup");
  await expect(page.locator(".oc-connection__agents li")).toHaveCount(12);
  await expect(page.locator(".oc-connection__agents")).toContainText("Claude Code");
  await expect(page.locator(".oc-connection__agents")).toContainText("Codex");
  await expect(page.locator("#agent-command")).toBeHidden();
  await expect(page.locator("#skip-agent")).toBeVisible();
  await expect(page.locator("#enter-workspace")).toHaveCount(0);
  await shot(page, "3-first-agent");
  await page.locator("#agent-terminal > summary").click();
  await expect(page.locator("#agent-command")).toContainText("claude mcp add --transport http oc http://127.0.0.1:8787/mcp");
  await page.locator("#agent-codex").click();
  await expect(page.locator("#agent-command")).toContainText("codex mcp login oc");

  // The first Agent arrives: the client settles into the Workspace on Agent › 连接.
  await page.evaluate(() => (window as unknown as { ocTest: { connectAgent(): void } }).ocTest.connectAgent());
  await expect(page.getByRole("heading", { level: 1, name: "Agent 已连接。" })).toBeVisible({ timeout: 10_000 });
  await page.waitForURL(/\/cockpit\?v=agent&agent_view=connections$/, { timeout: 10_000 });
});

test("a person without an Agent can go on, and the screen is then plain connection settings", async ({ page }) => {
  await scriptedHost(page, { accountUnavailable: true });
  await page.goto("/connect");
  // An unavailable account entry is explained and never blocks a private OC.
  await page.locator("#official-sign-in").click();
  await expect(page.locator("#official-sign-in-note")).toContainText("未配置官方账户入口");
  await page.locator("#sign-in-continue").click();

  await page.locator("#choose-join").click();
  await expect(page.locator(".oc-connection__ripple")).toHaveCount(0);
  await page.locator("#endpoint").fill("https://oc.example.com");
  await shot(page, "2-remote");
  await page.getByRole("button", { name: "连接", exact: true }).click();
  await expect(page.locator("#role-label")).toHaveText("已连接其他电脑上的 OC");
  await expect(page.locator("#skip-agent")).toBeVisible();
  expect((await host(page)).signIns).toBe(1);
  await page.locator("#skip-agent").click();
  await page.waitForURL(/\/cockpit$/);

  await page.goto("/connect");
  await expect(page.getByRole("heading", { level: 1, name: "一切就绪。" })).toBeVisible();
  await expect(page.locator(".oc-connection__steps, #skip-agent")).toHaveCount(0);
  await expect(page.locator("#enter-workspace")).toBeEnabled();
  await expect(page.locator("#agent-prompt")).toContainText("https://oc.example.com/mcp");
  await page.locator("#management > summary").click();
  await expect(page.getByRole("button", { name: "账户与套餐", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "退出登录", exact: true })).toBeVisible();
  await expect(page.locator("#disconnect")).toBeVisible();
  await shot(page, "4-settings");

  // Disconnecting returns to the two circles; the next OC gets its own first Agent step.
  await page.locator("#disconnect").click();
  await page.getByRole("alertdialog", { name: "确认断开连接" }).getByRole("button", { name: "确认", exact: true }).click();
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  await expect(page.locator(".oc-connection__ripple")).toHaveCount(2);
});

test("someone already set up goes straight to the Workspace, and an OC that already has Agents skips the first-Agent step", async ({ page }) => {
  await scriptedHost(page, { ready: true, agents: 2 });
  await page.goto("/connect?auto=1");
  await page.waitForURL(/\/cockpit$/);

  await page.evaluate(() => window.localStorage.clear());
  await page.goto("/connect");
  await expect(page.getByRole("heading", { level: 1, name: "一切就绪。" })).toBeVisible();
  await expect(page.locator("#agent-connected")).toBeVisible();
  await expect(page.locator("#skip-agent, .oc-connection__steps")).toHaveCount(0);
  expect((await host(page)).accounts).toBe(0);
});

test("a connect link opens the address form directly; reduced motion keeps the circles still", async ({ page }) => {
  await scriptedHost(page);
  await page.goto("/connect?endpoint=https%3A%2F%2Foc.example.com");
  await expect(page.locator("#endpoint")).toHaveValue("https://oc.example.com");
  expect((await host(page)).actions).not.toEqual(expect.arrayContaining(["connect-view"]));

  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  await page.getByRole("button", { name: "返回", exact: true }).click();
  const circle = page.locator(".oc-connection__ripple").first();
  await expect(circle).toBeVisible();
  expect(await circle.evaluate((node) => getComputedStyle(node, "::before").animationName)).toBe("none");
  await shot(page, "2-choose-reduced-motion");
});
