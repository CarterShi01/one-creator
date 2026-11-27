import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockM8OperationsApi, mockM9AgentApi, mockProbeApi } from "../../web/ui-contract/fixtures";
import { mockSharingApi } from "../../web/ui-contract/sharing-fixtures";

/**
 * The client's first run, against a scripted native host (`window.oc`).
 *
 * The real host is covered by the Electron journeys in `host/ui-tests`; this
 * contract pins what the person sees: one main path (this computer's OC, with
 * connecting another OC as a link), the browser confirmations that follow by
 * themselves, and then the Workspace itself — Agent › 接入新 Agent while no
 * Agent is connected (round two 08-C1 / 08-C8). Above all it pins what must never come back: a step that
 * a click, a stored flag or an opened window can mark as done.
 */

interface HostScript {
  /** The OC already exists and this computer is signed in. */
  readonly ready?: boolean;
  /** The official account entry cannot be opened. */
  readonly accountUnavailable?: boolean;
  /** Agents the OC already knows before anything is connected in this visit. */
  readonly agents?: number;
  /** The claim stays pending until the test accepts it. */
  readonly claimWaits?: boolean;
  /** How the browser approval of this computer ends. */
  readonly approval?: "allow" | "access_denied" | "identity_not_linked" | "sign_in_failed" | "pending";
  /** What the address answers when asked whether it is an OC. */
  readonly compatibility?: "ok" | "unknown_server" | "unsupported_api_contract";
  /** The OC the person just picked on their account page (remembered by the native host). */
  readonly chosen?: string;
}

const shot = (page: Page, name: string) => page.screenshot({ path: join("output", "first-run", `${name}.png`), fullPage: true });

async function scriptedHost(page: Page, script: HostScript = {}) {
  await page.addInitScript((options: HostScript) => {
    const KEY = "oc.test.host";
    const initial = {
      state: options.ready
        ? { mode: "create", endpoint: "http://127.0.0.1:8787", phase: "ready", local: { installed: true } }
        : { mode: null, endpoint: null, phase: "unconfigured" },
      signedIn: Boolean(options.ready), failure: null as string | null, waiting: false,
      ownerChecks: 0, claimAccepted: !options.claimWaits, claimLink: "2222-3333", agents: options.agents ?? 0,
      opened: [] as string[], claims: [] as string[], accounts: 0, choices: 0, signIns: 0, reopens: 0, cancels: 0,
      actions: [] as string[], chosen: options.chosen ?? null as string | null,
    };
    const read = (): typeof initial => JSON.parse(window.sessionStorage.getItem(KEY) ?? "null") ?? initial;
    const write = (value: typeof initial) => { window.sessionStorage.setItem(KEY, JSON.stringify(value)); return value; };
    const update = (change: (value: typeof initial) => void) => { const value = read(); change(value); return write(value); };
    const authListeners = new Set<(state: unknown) => void>();
    const authState = () => {
      const { state, signedIn, waiting, failure } = read();
      return {
        phase: signedIn ? "signed_in" : waiting ? "waiting" : "signed_out", origin: state.endpoint,
        account: signedIn ? "ada@example.com" : null, ...(failure && !signedIn && !waiting ? { failure } : {}),
      };
    };
    const announce = () => authListeners.forEach((listener) => listener(authState()));
    const claimUrl = () => `https://home.example/account#claim=${read().claimLink}`;
    Object.assign(window, {
      ocTest: {
        read,
        connectAgent: () => update((value) => { value.agents += 1; }),
        acceptClaim: () => update((value) => { value.claimAccepted = true; }),
        replaceClaim: () => update((value) => { value.claimLink = "4444-5555"; }),
      },
      oc: {
        platform: "linux",
        api: {
          request: async ({ path, method, headers, body }: { path: string; method?: string; headers?: Record<string, string>; body?: string }) => path === "/v1/work/dispatch"
            ? { status: 200, headers: {}, body: JSON.stringify({ agents: Array.from({ length: read().agents }, (_, index) => ({ agent_key: `agent-${index}`, agent: "mcp" })) }) }
            // Everything else is what the Workspace reads; the test routes it like the server would.
            : fetch(path, { ...(method ? { method } : {}), ...(headers ? { headers } : {}), ...(body ? { body } : {}) })
              .then(async (response) => ({ status: response.status, headers: Object.fromEntries(response.headers), body: await response.text() })),
        },
        auth: {
          status: async () => authState(),
          signIn: async () => {
            const approval = options.approval ?? "allow";
            update((value) => {
              value.signIns += 1; value.failure = null;
              if (approval === "allow") value.signedIn = true;
              else if (approval === "pending") value.waiting = true;
              else value.failure = approval;
            });
            announce();
            if (approval === "pending") await new Promise(() => {});
            return approval === "allow" ? authState() : { ...authState(), error: "native words" };
          },
          reopen: async () => { update((value) => { value.reopens += 1; }); return authState(); },
          cancel: async () => { update((value) => { value.cancels += 1; value.waiting = false; value.failure = "cancelled"; }); announce(); return authState(); },
          signOut: async () => { update((value) => { value.signedIn = false; }); return authState(); },
          onChange: (listener: (state: unknown) => void) => { authListeners.add(listener); return () => authListeners.delete(listener); },
        },
        server: {
          invoke: async (action: string, input: { endpoint?: string } = {}) => action === "doctor"
            ? { ...update((value) => { value.actions.push(action); }).state, doctor: { host_ready: true, checks: [] } } as never
            : update((value) => {
            value.actions.push(action);
            const pending = () => ({ mode: "create", endpoint: "http://127.0.0.1:8787", phase: "authorization-required", local: { installed: true },
              authorization: { verificationUrl: `https://home.example/account#claim=${value.claimLink}`, securityCode: "0123456789abcdef" } });
            if (action === "create") value.state = pending() as never;
            if (action === "owner-continue") {
              // The person accepts the claim in the browser between two checks.
              value.ownerChecks += 1;
              const accepted = value.claimAccepted && (options.claimWaits || value.ownerChecks > 1);
              value.state = (accepted ? { ...value.state, phase: "ready", authorization: null } : pending()) as never;
            }
            if (action === "connect-view") value.state = { mode: "join", endpoint: input.endpoint ?? null, phase: "ready", viewerOnly: true } as never;
            if (action === "disconnect-view") { value.state = { mode: null, endpoint: null, phase: "unconfigured" } as never; value.signedIn = false; value.failure = null; }
          }).state as never,
          compatibility: async () => (options.compatibility ?? "ok") === "ok" || !read().state.mode || read().state.mode === "create"
            ? { compatible: true, productVersion: "test" } : { compatible: false, reason: options.compatibility },
          onState: () => () => {},
        },
        openAccount: async () => {
          if (options.accountUnavailable) throw new Error("此开发预览未配置官方账户入口。私有 OC 仍可使用。");
          update((value) => { value.accounts += 1; });
        },
        chooseAccountOc: async () => {
          if (options.accountUnavailable) throw new Error("此开发预览未配置官方账户入口。私有 OC 仍可使用。");
          update((value) => { value.choices += 1; });
        },
        takeChosenOc: async () => { const origin = read().chosen; update((value) => { value.chosen = null; }); return { origin }; },
        openOwnerClaim: async () => { update((value) => { value.claims.push(claimUrl()); }); return { opened: true }; },
        openExternal: async (url: string) => { update((value) => { value.opened.push(url); }); return { opened: true }; },
        openMenu: async () => {},
      },
    });
  }, script);
}

const host = (page: Page) => page.evaluate(() => (window as unknown as { ocTest: { read(): Record<string, unknown> } }).ocTest.read());
const phases = async (page: Page) => JSON.parse(await page.locator("#diagnostics").textContent() ?? "{}").phases as Record<string, string>;

const AGENT_CONNECT = /\/cockpit\?v=agent&agent_view=connect$/;

test.describe("share handoff", () => {
  const share = `share_${"x".repeat(24)}`;
  const shareUrl = `https://official.example.test/share/${share}`;
  test.beforeEach(async ({ page }) => {
    await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page);
    await mockM6KnowledgeSystemApi(page); await mockM8OperationsApi(page); await mockM9AgentApi(page);
  });

  test("opens only the exact target share preview and reload restores without another download or commit", async ({ page }) => {
    await scriptedHost(page, { ready: true, agents: 1 });
    const sharing = await mockSharingApi(page, { shareId: share, shareUrl });
    await page.goto(`/connect?${new URLSearchParams({ share, share_instance: sharing.instanceId })}`);
    await expect(page.getByRole("region", { name: "导入预览", exact: true })).toBeVisible();
    const opened = new URL(page.url());
    expect(opened.searchParams.get("share")).toBe(share);
    expect(opened.searchParams.get("share_instance")).toBe(sharing.instanceId);
    expect(opened.searchParams.get("share_intent")).toBe("import");
    await expect(page.getByRole("textbox", { name: "官方分享链接", exact: true })).toHaveValue(shareUrl);
    expect(sharing.writes.map((write) => write.path)).toEqual(["/import/preview"]);
    await page.reload();
    await expect(page.getByRole("region", { name: "导入预览", exact: true })).toBeVisible();
    await expect.poll(() => sharing.reads.some((read) => read.startsWith("/import/preview?id="))).toBe(true);
    expect(sharing.writes.map((write) => write.path)).toEqual(["/import/preview"]);
    expect((await host(page)).actions).not.toContain("connect-view");
    expect((await host(page)).signIns).toBe(0);
  });

  test("wrong instance never reads the share or starts an import", async ({ page }) => {
    await scriptedHost(page, { ready: true });
    const sharing = await mockSharingApi(page, { shareId: share, shareUrl });
    await page.goto(`/connect?${new URLSearchParams({ share, share_instance: "another-owned-instance" })}`);
    await expect(page.locator("#feedback")).toContainText("当前连接的 OC 不是官网所选目标");
    expect(sharing.writes).toEqual([]);
    expect(sharing.reads.some((read) => read.startsWith("/item"))).toBe(false);
    expect((await host(page)).actions).not.toContain("connect-view");
    await page.getByRole("button", { name: "取消分享接入", exact: true }).click();
    await expect(page).not.toHaveURL(/share_instance=/);
  });

  test("retains intent through the host's route reset and waits for explicit connection consent", async ({ page }) => {
    const origin = "https://target.example.test";
    await scriptedHost(page, { agents: 1, chosen: origin });
    const sharing = await mockSharingApi(page, { shareId: share, shareUrl });
    sharing.instanceId = "selected-remote-instance";
    await page.goto(`/connect?${new URLSearchParams({ share, share_instance: sharing.instanceId, endpoint: origin })}`);
    await expect(page.locator("#join-target")).toHaveText("target.example.test");
    expect((await host(page)).actions).not.toContain("connect-view");
    await page.evaluate(() => {
      history.replaceState(null, "", "/connect");
      window.dispatchEvent(new Event("cockpit-route-change"));
    });
    await expect(page).toHaveURL(/share_instance=selected-remote-instance/);
    await page.locator("#join-confirm-submit").click();
    await expect(page.getByRole("region", { name: "导入预览", exact: true })).toBeVisible();
    const actions = (await host(page)).actions;
    if (!Array.isArray(actions)) throw new Error("Scripted native action history is unavailable");
    expect(actions.filter((action: unknown) => action === "connect-view")).toHaveLength(1);
    expect((await host(page)).signIns).toBe(1);
    expect(sharing.writes.map((write) => write.path)).toEqual(["/import/preview"]);
  });
});

test("first run starts with one main path, then the browser confirmations follow by themselves", async ({ page }) => {
  await scriptedHost(page);
  // A flag an older release stored proves nothing: it is ignored and removed.
  await page.addInitScript(() => { if (!window.sessionStorage.getItem("seeded")) { window.localStorage.setItem("oc.client.first-run.signed-in", "1"); window.sessionStorage.setItem("seeded", "1"); } });
  await page.goto("/connect");

  // Step one is the real choice. There is no "sign in first" page and nothing to mark as signed in.
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  const circles = page.locator(".oc-connection__ripple");
  await expect(circles).toHaveCount(1);
  await expect(circles.nth(0)).toContainText("在这台电脑上开始");
  await expect(page.locator("#choose-join")).toContainText("连接它");
  await expect(page.locator("#official-sign-in, #sign-in-continue")).toHaveCount(0);
  await expect(page.locator(".oc-connection__main")).not.toContainText("我已登录");
  await expect(page.locator(".oc-connection__main :is(input, pre, form, #management)")).toHaveCount(0);
  await expect(page.locator(".oc-connection__main button:visible")).toHaveCount(2);
  await expect(page.locator('.oc-connection__steps li[aria-current="step"]')).toHaveText(/启动或连接/);
  expect(await page.evaluate(() => window.localStorage.getItem("oc.client.first-run.signed-in"))).toBeNull();
  const box = await circles.nth(0).boundingBox();
  expect(Math.abs(box!.width - box!.height)).toBeLessThan(1);
  await shot(page, "1-choose");
  expect((await host(page)).accounts).toBe(0);

  // Choosing this computer chains the claim and this computer's approval without another click,
  // then the Workspace opens on Agent › 接入新 Agent: the one place that explains connecting.
  await circles.nth(0).click();
  await page.waitForURL(AGENT_CONNECT, { timeout: 20_000 });
  const chained = await host(page);
  // The claim page is opened once, by the native host from the OC's own answer, without an "open this page?" question.
  expect(chained.claims).toEqual(["https://home.example/account#claim=2222-3333"]);
  expect(chained.opened).toEqual([]);
  expect(chained.signIns).toBe(1);
  expect(chained.actions).toEqual(expect.arrayContaining(["doctor", "create", "owner-continue"]));
});

test("a pending claim waits by itself: nothing to click here, it can be reopened or cancelled, and it continues when accepted", async ({ page }) => {
  await scriptedHost(page, { claimWaits: true });
  await page.goto("/connect");
  await page.locator("#create-submit").click();

  await expect(page.getByRole("heading", { level: 1, name: "在浏览器里确认" })).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('.oc-connection__steps li[aria-current="step"]')).toHaveText(/在浏览器确认/);
  const claim = page.locator("#authorization-step");
  await expect(claim).toHaveAttribute("data-state", "waiting");
  await expect(claim).toContainText("这里会自动继续");
  await expect(claim.locator("#owner-security-code")).toHaveText("0123456789abcdef");
  // No control lets the person declare the claim done.
  await expect(page.locator(".oc-connection__main")).not.toContainText("我已确认");
  await expect(page.locator("#owner-continue")).toHaveCount(0);
  await expect(page.locator("#sign-in")).toBeDisabled();
  await expect.poll(async () => (await host(page)).claims).toEqual(["https://home.example/account#claim=2222-3333"]);
  expect(await phases(page)).toEqual({ accountPhase: "unknown", instancePhase: "claim_pending", devicePhase: "target_selected", agentPhase: "unknown" });
  // The copyable diagnostics never carry the one-time claim code.
  await expect(page.locator("#diagnostics")).not.toContainText("2222-3333");
  await shot(page, "2-claim-pending");

  // Closed the tab? The same page opens again.
  await page.locator("#owner-reopen").click();
  await expect.poll(async () => ((await host(page)).claims as string[]).length).toBe(2);

  // The link expired and was replaced: the person is told; no tab opens behind their back.
  await page.evaluate(() => (window as unknown as { ocTest: { replaceClaim(): void } }).ocTest.replaceClaim());
  await expect(claim).toContainText("认领链接已经过期", { timeout: 15_000 });
  expect(((await host(page)).claims as string[]).length).toBe(2);
  await page.locator("#owner-reopen").click();
  await expect.poll(async () => ((await host(page)).claims as string[]).at(-1)).toBe("https://home.example/account#claim=4444-5555");
  await expect(claim).not.toContainText("认领链接已经过期");

  // Accepted in the browser: the Owner is finished and this computer's approval starts, with no click here.
  expect((await host(page)).signIns).toBe(0);
  await page.evaluate(() => (window as unknown as { ocTest: { acceptClaim(): void } }).ocTest.acceptClaim());
  await page.waitForURL(AGENT_CONNECT, { timeout: 20_000 });
  expect((await host(page)).signIns).toBe(1);
});

test("cancelling a pending claim changes nothing, and the claim is still noticed when it is accepted elsewhere", async ({ page }) => {
  await scriptedHost(page, { claimWaits: true });
  await page.goto("/connect");
  await page.locator("#create-submit").click();
  await expect(page.locator("#owner-cancel")).toBeVisible({ timeout: 20_000 });
  await page.locator("#owner-cancel").click();

  // The OC keeps running, unclaimed; the person can start the claim again whenever they like.
  await expect(page.getByRole("heading", { level: 1, name: "你的 OC 已在这台电脑上运行。" })).toBeVisible();
  await expect(page.locator("#owner-continue")).toHaveText("在浏览器中认领");
  // No button that can never be pressed (08-D5).
  await expect(page.locator("#enter-workspace")).toHaveCount(0);
  expect(((await host(page)).state as { phase: string }).phase).toBe("authorization-required");
  const before = ((await host(page)).claims as string[]).length;

  // Accepted in a tab that is still open: noticed without opening anything, and without signing in unasked.
  await page.evaluate(() => (window as unknown as { ocTest: { acceptClaim(): void } }).ocTest.acceptClaim());
  await expect(page.locator("#authorization-step")).toHaveCount(0, { timeout: 15_000 });
  expect(((await host(page)).claims as string[]).length).toBe(before);
  expect((await host(page)).signIns).toBe(0);
  await expect(page.locator("#sign-in")).toBeEnabled();
  await page.locator("#sign-in").click();
  await page.waitForURL(AGENT_CONNECT, { timeout: 20_000 });
});

test("connecting by address goes straight into the Workspace, and its connection is then managed on 连接", async ({ page }) => {
  await mockProbeApi(page); await mockM6TodayApi(page);
  await scriptedHost(page, { accountUnavailable: true });
  await page.goto("/connect");
  await page.locator("#choose-join").click();
  await expect(page.locator(".oc-connection__ripple")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1, name: "连接我的 OC" })).toBeVisible();

  // An unavailable account entry is explained and never blocks a private OC: the address still works.
  await page.locator("#choose-from-account").click();
  await expect(page.locator("#account-note")).toContainText("未配置官方账户入口");
  await expect(page.locator("#endpoint")).toBeHidden();
  await page.locator("#join-address > summary").click();
  await page.locator("#endpoint").fill("https://oc.example.com");
  await shot(page, "2-remote");
  await page.getByRole("button", { name: "连接", exact: true }).click();
  await page.waitForURL(AGENT_CONNECT, { timeout: 20_000 });
  expect((await host(page)).signIns).toBe(1);

  // A connected computer manages its connection on 连接 inside the Workspace, not on the first-run screen.
  await page.goto("/connect");
  await page.waitForURL(/\/cockpit\?v=connection/, { timeout: 20_000 });
  const chain = page.locator(".oc-connection-page__chain");
  await expect(chain.getByRole("article", { name: "主机" })).toContainText("oc.example.com");
  await expect(chain.getByRole("article", { name: "连接" })).toContainText("已授权");
  // The Agent panel lives only in the Workspace (08-C8), and 连接 holds no update control.
  await expect(page.locator(".agent-instructions, #agent-command")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /更新/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "在这台电脑上退出登录" })).toBeVisible();
  await shot(page, "4-settings");

  // Disconnecting, after a confirmation that names the host, returns to the first screen.
  await page.getByRole("button", { name: "断开", exact: true }).click();
  const confirm = page.getByRole("alertdialog", { name: "断开这台电脑与 oc.example.com 的连接？" });
  await expect(confirm).toContainText("那边的数据、其他设备和 Agent 都不受影响");
  await confirm.getByRole("button", { name: "断开", exact: true }).click();
  await page.waitForURL(/\/connect/, { timeout: 20_000 });
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  await expect(page.locator(".oc-connection__ripple")).toHaveCount(1);
});

test("connect my OC: the account page is only a place to choose; the OC chosen there connects without a second question", async ({ page }) => {
  await scriptedHost(page, { chosen: "https://oc.example.com" });
  await page.goto("/connect");
  await page.locator("#choose-join").click();
  await page.locator("#choose-from-account").click();
  await expect(page.locator("#account-note")).toContainText("选好要连接的 OC 后，会自动回到这里");
  expect((await host(page)).choices).toBe(1);
  // Opening the account page proves nothing and connects nothing.
  expect((await host(page)).actions).not.toContain("connect-view");
  expect((await host(page)).signIns).toBe(0);
  await shot(page, "2-connect-my-oc");

  // The link the account page sends back names an address; the native host remembers it was asked for.
  await page.goto("/connect?endpoint=https%3A%2F%2Foc.example.com");
  await page.waitForURL(AGENT_CONNECT, { timeout: 20_000 });
  const done = await host(page);
  expect(done.actions).toContain("connect-view");
  expect((done.state as { endpoint: string }).endpoint).toBe("https://oc.example.com");
  expect(done.signIns).toBe(1);
  expect(new URL(page.url()).searchParams.get("endpoint")).toBeNull();
});

test("a connect link nobody asked for only shows its target; the person decides, and a reload does not repeat it", async ({ page }) => {
  await scriptedHost(page);
  await page.goto("/connect?endpoint=https%3A%2F%2Foc.example.com");
  await expect(page.locator("#join-target")).toHaveText("oc.example.com");
  await expect(page.locator("#join-confirm")).toContainText("https://oc.example.com");
  expect((await host(page)).actions).not.toContain("connect-view");
  // The address is consumed: a restored window cannot replay the link.
  expect(new URL(page.url()).search).toBe("");
  await shot(page, "2-link-target");

  await page.getByRole("button", { name: "换一个", exact: true }).click();
  await expect(page.locator("#choose-from-account")).toBeVisible();
  await page.goto("/connect?endpoint=https%3A%2F%2Foc.example.com");
  await page.locator("#join-confirm-submit").click();
  await page.waitForURL(AGENT_CONNECT, { timeout: 20_000 });
  expect((await host(page)).actions).toContain("connect-view");

  // Already connected: another link changes nothing and says how to switch.
  await page.goto("/connect?endpoint=https%3A%2F%2Fother.example.com");
  await expect(page.locator("#feedback")).toContainText("请先在下方「管理」里断开当前连接");
  expect(((await host(page)).state as { endpoint: string }).endpoint).toBe("https://oc.example.com");
});

for (const [approval, words, accountPhase] of [
  ["access_denied", "你在浏览器里选择了不允许", "cancelled"],
  ["identity_not_linked", "不是这个 OC 的所有者", "failed"],
  ["sign_in_failed", "你已经在用的 OC 不受影响", "failed"],
] as const) {
  test(`an approval that ends as ${approval} is said in plain words and never counts as signed in`, async ({ page }) => {
    await scriptedHost(page, { approval });
    await page.goto("/connect");
    await page.locator("#choose-join").click();
    await page.locator("#join-address > summary").click();
    await page.locator("#endpoint").fill("https://oc.example.com");
    await page.getByRole("button", { name: "连接", exact: true }).click();

    await expect(page.locator("#device-error")).toContainText(words);
    await expect(page.locator("#sign-in")).toHaveText("再试一次");
    await expect(page.locator("#skip-agent, #enter-workspace:enabled")).toHaveCount(0);
    await expect(page.locator("#device-step")).not.toContainText("已连接");
    await page.locator("details:has(> #diagnostics) > summary").click();
    expect(await phases(page)).toMatchObject({ accountPhase, devicePhase: "server_verified" });
    // Trying again is the person's own action; nothing retries behind their back.
    expect((await host(page)).signIns).toBe(1);
    await page.locator("#sign-in").click();
    await expect.poll(async () => (await host(page)).signIns).toBe(2);
  });
}

test("while the browser approval is open the screen waits; it can be reopened or cancelled", async ({ page }) => {
  await scriptedHost(page, { approval: "pending" });
  await page.goto("/connect");
  await page.locator("#choose-join").click();
  await page.locator("#join-address > summary").click();
  await page.locator("#endpoint").fill("https://oc.example.com");
  await page.getByRole("button", { name: "连接", exact: true }).click();

  await expect(page.locator("#device-step")).toHaveAttribute("data-state", "waiting");
  await expect(page.locator("#device-step")).toContainText("这里会自动继续");
  await expect(page.locator("#sign-in")).toHaveCount(0);
  await page.locator("details:has(> #diagnostics) > summary").click();
  expect(await phases(page)).toMatchObject({ accountPhase: "browser_auth_pending", devicePhase: "browser_authorization_pending" });
  await shot(page, "2-device-pending");
  await page.locator("#sign-in-reopen").click();
  await expect.poll(async () => (await host(page)).reopens).toBe(1);
  await page.locator("#sign-in-cancel").click();
  await expect(page.locator("#sign-in")).toBeVisible();
  expect((await host(page)).cancels).toBe(1);
  // A cancel is not an error to explain.
  await expect(page.locator("#device-error")).toHaveCount(0);
  expect(((await host(page)).state as { mode: string }).mode).toBe("join");
});

for (const [compatibility, words] of [
  ["unknown_server", "这个地址上没有找到 OC"],
  ["unsupported_api_contract", "版本与当前应用不匹配"],
] as const) {
  test(`an address that answers ${compatibility} is not kept and nobody is asked to approve anything`, async ({ page }) => {
    await scriptedHost(page, { compatibility });
    await page.goto("/connect");
    await page.locator("#choose-join").click();
    await page.locator("#join-address > summary").click();
    await page.locator("#endpoint").fill("https://not-oc.example.com");
    await page.getByRole("button", { name: "连接", exact: true }).click();
    await expect(page.locator("#feedback")).toContainText(words);
    const after = await host(page);
    expect((after.state as { mode: string | null }).mode).toBeNull();
    expect(after.actions).toEqual(expect.arrayContaining(["connect-view", "disconnect-view"]));
    expect(after.signIns).toBe(0);
    await expect(page.locator("#phase")).toHaveText("尚未开始");
  });
}

test("someone already set up goes straight to the Workspace and is not walked through getting started again", async ({ page }) => {
  await mockProbeApi(page); await mockM6TodayApi(page);
  await scriptedHost(page, { ready: true, agents: 2 });
  await page.goto("/connect?auto=1");
  await page.waitForURL(/\/cockpit$/);

  // A computer that was already set up is not walked through getting started again.
  await page.evaluate(() => window.localStorage.clear());
  await page.goto("/connect");
  // Already connected: it goes on to 连接 in the Workspace, never back through getting started.
  await page.waitForURL(/\/cockpit\?v=connection/, { timeout: 20_000 });
  await expect(page.locator("#skip-agent, .oc-connection__steps, .agent-instructions")).toHaveCount(0);
  expect((await host(page)).accounts).toBe(0);
});

test("reduced motion keeps the circles still", async ({ page }) => {
  await scriptedHost(page);
  await page.goto("/connect");
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "dark" });
  const circle = page.locator(".oc-connection__ripple").first();
  await expect(circle).toBeVisible();
  expect(await circle.evaluate((node) => getComputedStyle(node, "::before").animationName)).toBe("none");
  await shot(page, "1-choose-reduced-motion");
});
