import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";
import type { NativeApiRequest, UpdateState } from "../src/native";
import { mockM5Api, mockM6KnowledgeSystemApi, mockM6TodayApi, mockProbeApi } from "../../web/ui-contract/fixtures";

// macOS keeps its window buttons inside the client, at the top-left corner, and
// the window has no title bar to be moved by. These tests run the interface in
// a browser with the platform the native host would report; they check the room
// left for the buttons and the strip the window is dragged by. They do not
// check the native buttons themselves: that needs a Mac.

/** Where the native host puts the buttons (host/lib/mac-chrome.cjs), with a margin. */
const BUTTONS = { left: 0, top: 0, right: 14 + 56 + 6, bottom: 40 };

async function nativeHost(page: Page, platform: string, state: { mode: string | null; phase: string } = { mode: "join", phase: "ready" },
  lastUpdate: UpdateState["lastUpdate"] = null) {
  await page.addInitScript(({ platform, state, lastUpdate }) => {
    const update: UpdateState = { phase: "up-to-date", currentVersion: "0.4.18", availableVersion: "0.4.18", channel: "dev-preview",
      releaseNotes: [], progress: 0, rollbackReady: true, rollbackIssue: null, lastUpdate, error: null,
      notice: platform === "darwin" ? "官网当前发布的版本还没有 Mac 安装包。Mac 版本发布后，可以在这里升级。" : null };
    Object.assign(window, {
      oc: {
        platform,
        api: { request: async (request: NativeApiRequest) => {
          const response = await fetch(request.path, { method: request.method ?? "GET", headers: request.headers, body: request.body });
          return { status: response.status, headers: Object.fromEntries(response.headers), body: await response.text() };
        } },
        server: {
          invoke: async () => ({ mode: state.mode, endpoint: state.mode ? location.origin : null, phase: state.phase, viewerOnly: state.mode === "join" }),
          compatibility: async () => ({ compatible: true }), onState: () => () => {},
        },
        auth: { status: async () => ({ phase: "signed_in", origin: location.origin, account: "e2e" }), onChange: () => () => {} },
        updates: { status: async () => update, check: async () => update, download: async () => update, install: async () => update, onChange: () => () => {} },
        openAccount: async () => {}, openMenu: async () => {}, openExternal: async () => ({ opened: true }),
        takeChosenOc: async () => ({ origin: null }),
        windowState: {
          read: async () => ({ fullScreen: false }),
          observe: (listener: (state: { fullScreen: boolean }) => void) => {
            (window as Window & { ocFullScreen?: (value: boolean) => void }).ocFullScreen = (value) => listener({ fullScreen: value });
            return () => {};
          },
        },
      },
    });
  }, { platform, state, lastUpdate });
}

const region = (page: Page, selector: string) => page.locator(selector).first().evaluate((element) => {
  const style = getComputedStyle(element);
  return style.getPropertyValue("app-region") || style.getPropertyValue("-webkit-app-region") || "none";
});

/** Visible controls whose box reaches into the corner the native buttons occupy. */
const underButtons = (page: Page) => page.evaluate((corner) => [...document.querySelectorAll<HTMLElement>("button, a, input, [role=button], .oc-brand-mark, strong")]
  .filter((element) => {
    const box = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return box.width > 0 && box.height > 0 && style.visibility !== "hidden" && style.display !== "none"
      && !element.classList.contains("oc-skip-link")
      && box.left < corner.right && box.right > corner.left && box.top < corner.bottom && box.bottom > corner.top;
  }).map((element) => `${element.tagName.toLowerCase()}.${element.className}`), BUTTONS);

test.beforeEach(async ({ page }) => {
  await mockProbeApi(page); await mockM5Api(page); await mockM6TodayApi(page); await mockM6KnowledgeSystemApi(page);
});

test("the macOS workspace keeps its corner free for the window buttons and can be moved by its top strip", async ({ page }) => {
  await nativeHost(page, "darwin");
  await page.goto("/cockpit");
  const shell = page.locator('[data-workspace-shell="desktop"]');
  await expect(shell).toHaveAttribute("data-platform", "darwin");

  expect(await underButtons(page)).toEqual([]);
  expect(await region(page, ".oc-desktop-workspace__identity")).toBe("drag");
  expect(await region(page, "[data-desktop-header]")).toBe("drag");
  // Every control in the header is still a control: none of them is part of the drag strip.
  const children = await page.locator("[data-desktop-header] > *").evaluateAll((elements) => elements.map((element) => {
    const style = getComputedStyle(element);
    return style.getPropertyValue("app-region") || style.getPropertyValue("-webkit-app-region");
  }));
  expect(children.length).toBeGreaterThan(3);
  expect(new Set(children)).toEqual(new Set(["no-drag"]));
  // Below the buttons the host mark is whole: the product and the host it works on, not cut off.
  const name = page.locator(".oc-desktop-workspace__identity .oc-host-mark__text > strong");
  await expect(name).toBeVisible();
  const host = page.locator(".oc-desktop-workspace__identity .oc-host-mark__text > small > span");
  expect(await host.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  expect((await page.locator(".oc-host-mark__trigger").boundingBox())!.y).toBeGreaterThanOrEqual(BUTTONS.bottom);
  expect(await name.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  // There is free strip left to take hold of, between the path and the controls on the right.
  const gap = await page.evaluate(() => {
    const path = document.querySelector(".oc-desktop-workspace__breadcrumb")!.getBoundingClientRect();
    const jump = document.querySelector("[data-desktop-command-trigger]")!.getBoundingClientRect();
    return jump.left - path.right;
  });
  expect(gap).toBeGreaterThan(120);
  await page.screenshot({ path: join("output", "macos-window", "workspace.png") });

  // Collapsed, the sidebar is narrower than the buttons: the header starts after them.
  await page.locator("[data-desktop-collapse]").click();
  await expect(shell).toHaveAttribute("data-sidebar-collapsed", "true");
  expect(await underButtons(page)).toEqual([]);
  const collapse = await page.locator("[data-desktop-collapse]").boundingBox();
  expect(collapse!.x).toBeGreaterThanOrEqual(BUTTONS.right);
  await page.screenshot({ path: join("output", "macos-window", "workspace-collapsed.png") });
  await page.locator("[data-desktop-collapse]").click();
  await expect(name).toBeVisible();
});

test("Windows keeps room for its controls and its hidden title bar can move the window", async ({ page }) => {
  await nativeHost(page, "win32");
  await page.goto("/cockpit");
  await expect(page.locator('[data-workspace-shell="desktop"]')).toHaveAttribute("data-platform", "win32");
  const header = page.locator("[data-desktop-header]");
  expect(await header.evaluate((element) => getComputedStyle(element).paddingRight)).toBe("148px");
  expect(await header.evaluate((element) => getComputedStyle(element).paddingLeft)).toBe("12px");
  expect(await region(page, "[data-desktop-header]")).toBe("drag");
  expect(await region(page, ".oc-desktop-workspace__identity")).toBe("drag");
  const children = await page.locator("[data-desktop-header] > *").evaluateAll((elements) => elements.map((element) => {
    const style = getComputedStyle(element);
    return style.getPropertyValue("app-region") || style.getPropertyValue("-webkit-app-region");
  }));
  expect(children.length).toBeGreaterThan(3);
  expect(new Set(children)).toEqual(new Set(["no-drag"]));
  expect(await page.locator(".oc-desktop-workspace__identity").evaluate((element) => getComputedStyle(element).paddingLeft)).toBe("16px");
  await page.locator("[data-desktop-collapse]").click();
  expect(await header.evaluate((element) => getComputedStyle(element).paddingLeft)).toBe("12px");
  await expect(page.locator(".oc-desktop-workspace__identity .oc-brand-mark")).toBeVisible();
});

test("the macOS connection screen leaves the same corner free", async ({ page }) => {
  await nativeHost(page, "darwin", { mode: null, phase: "unconfigured" });
  await page.goto("/connect");
  await expect(page.locator(".oc-connection")).toHaveAttribute("data-platform", "darwin");
  await expect(page.locator("#phase")).toHaveText("尚未开始");
  expect(await underButtons(page)).toEqual([]);
  expect(await region(page, "[data-connection-header]")).toBe("drag");
  expect(await region(page, ".oc-connection__brand")).toBe("no-drag");
  await page.screenshot({ path: join("output", "macos-window", "connection.png") });
});

test("应用设置 › 关于与更新 on macOS says plainly that there is no Mac installer yet", async ({ page }) => {
  await nativeHost(page, "darwin", { mode: "join", phase: "ready" });
  // An old /connect?updates=1 link from a connected computer lands on 应用设置 › 关于与更新.
  await page.goto("/connect?updates=1");
  await page.waitForURL(/v=settings&settings_view=updates/, { timeout: 20_000 });
  const updates = page.getByRole("region", { name: "关于与更新" });
  await expect(updates.getByText("OC 应用 0.4.18 · 这台电脑")).toBeVisible();
  await expect(updates.getByText("还没有 Mac 安装包")).toBeVisible();
  await expect(updates.getByRole("button", { name: "检查更新", exact: true })).toBeVisible();
  expect(await underButtons(page)).toEqual([]);
});

test("a system with no in-app update shows no update control", async ({ page }) => {
  await nativeHost(page, "linux");
  await page.goto("/cockpit?v=settings&settings_view=updates");
  await expect(page.getByText("这台电脑的系统没有应用内更新")).toBeVisible();
  await expect(page.getByRole("button", { name: /检查更新|重启并更新/ })).toHaveCount(0);
});

test("a macOS screen shown before the shell still has a strip to move the window by", async ({ page }) => {
  await nativeHost(page, "darwin");
  await page.route("**/v1/me", (route) => route.fulfill({ status: 503, json: { detail: "unavailable" } }));
  await page.goto("/cockpit");
  const recovery = page.locator("#root > .oc-next-recovery");
  await expect(recovery).toContainText("无法确认当前会话", { timeout: 60_000 });
  const strip = page.locator("#root > .oc-mac-drag-strip");
  expect(await region(page, "#root > .oc-mac-drag-strip")).toBe("drag");
  expect(await strip.boundingBox()).toEqual({ x: 0, y: 0, width: page.viewportSize()!.width, height: 40 });
  // The retry control stays below the strip, so it can still be pressed.
  const retry = await recovery.getByRole("button").first().boundingBox();
  expect(retry!.y).toBeGreaterThan(40);
});

test("the strip is only there when no header is: not over the workspace, not over the connection screen", async ({ page }) => {
  await nativeHost(page, "darwin");
  await page.goto("/cockpit");
  await expect(page.locator('[data-workspace-shell="desktop"]')).toBeVisible();
  await expect(page.locator(".oc-mac-drag-strip")).toHaveCount(1);
  await expect(page.locator(".oc-mac-drag-strip")).toBeHidden();
  await page.goto("/connect");
  await expect(page.locator(".oc-connection")).toBeVisible();
  await expect(page.locator(".oc-mac-drag-strip")).toBeHidden();
});

test("Windows never renders the strip, even on a screen without a header", async ({ page }) => {
  await nativeHost(page, "win32");
  await page.route("**/v1/me", (route) => route.fulfill({ status: 503, json: { detail: "unavailable" } }));
  await page.goto("/cockpit");
  await expect(page.locator("#root > .oc-next-recovery")).toContainText("无法确认当前会话", { timeout: 60_000 });
  await expect(page.locator(".oc-mac-drag-strip")).toHaveCount(0);
});

test("in full screen macOS shows no window buttons, and the interface takes its corner back", async ({ page }) => {
  await nativeHost(page, "darwin");
  await page.goto("/cockpit");
  const identity = page.locator(".oc-desktop-workspace__identity");
  const mark = identity.locator(".oc-brand-mark");
  const paddingLeft = (selector: string) => page.locator(selector).first().evaluate((element) => getComputedStyle(element).paddingLeft);
  const paddingTop = (selector: string) => page.locator(selector).first().evaluate((element) => getComputedStyle(element).paddingTop);
  await expect(identity).toBeVisible();
  // The window buttons own the top strip; the host mark sits below it.
  expect(await paddingTop(".oc-desktop-workspace__identity")).toBe("40px");
  expect(await underButtons(page)).toEqual([]);

  const fullScreen = (value: boolean) => page.evaluate((next) => (window as Window & { ocFullScreen: (value: boolean) => void }).ocFullScreen(next), value);
  await fullScreen(true);
  await expect(page.locator("html")).toHaveAttribute("data-oc-fullscreen", "");
  expect(await paddingTop(".oc-desktop-workspace__identity")).toBe("0px");
  await expect(mark).toBeVisible();
  await page.locator("[data-desktop-collapse]").click();
  expect(await paddingLeft("[data-desktop-header]")).toBe("12px");
  await expect(mark).toBeVisible();
  await page.screenshot({ path: join("output", "macos-window", "workspace-fullscreen-collapsed.png") });

  await fullScreen(false);
  await expect(page.locator("html")).not.toHaveAttribute("data-oc-fullscreen", "");
  expect(await paddingLeft("[data-desktop-header]")).toBe("36px");
  expect(await underButtons(page)).toEqual([]);
  await page.locator("[data-desktop-collapse]").click();
  expect(await paddingTop(".oc-desktop-workspace__identity")).toBe("40px");
  expect(await underButtons(page)).toEqual([]);

  // The connection screen (kept on screen for a connected computer with stay=1) leaves the same corner.
  await page.goto("/connect?stay=1");
  expect(await paddingLeft("[data-connection-header]")).toBe("88px");
  await fullScreen(true);
  expect(await paddingLeft("[data-connection-header]")).toBe("16px");
});

test("Windows never takes the full-screen attribute", async ({ page }) => {
  await nativeHost(page, "win32");
  await page.goto("/cockpit");
  await expect(page.locator('[data-workspace-shell="desktop"]')).toBeVisible();
  // The Windows host has the same bridge member; the interface does not listen to it.
  expect(await page.evaluate(() => typeof (window as Window & { ocFullScreen?: unknown }).ocFullScreen)).toBe("undefined");
  await expect(page.locator("html")).not.toHaveAttribute("data-oc-fullscreen", "");
});

test("an update that was interrupted and put back is said in plain words", async ({ page }) => {
  await nativeHost(page, "darwin", { mode: "join", phase: "ready" }, {
    status: "interrupted", observedAt: "2026-11-20T08:00:00Z", candidateVersion: "0.4.19", rollbackVersion: "0.4.18",
    failure: "The update was interrupted before it finished.",
  });
  await page.goto("/cockpit?v=settings&settings_view=updates");
  const updates = page.getByRole("region", { name: "关于与更新" });
  await expect(updates.getByText("上次更新被打断（例如注销或关机），已回到 0.4.18，可以重新更新。")).toBeVisible();
  // It is not also reported as a failed health check or a missing receipt.
  await expect(updates.getByText("没有通过健康检查")).toHaveCount(0);
  await expect(updates.getByText("没有留下完成记录")).toHaveCount(0);
});
