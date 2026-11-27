import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

// The phone's Agent tab (/m/chat) was retired in round two (08-D4); old links land on /m.
test("J14 手机保留待处理、工作、资料和用户中心，旧的 Agent 入口回到待处理", journey({
  id: "J14", area: "mobile", risk: "critical", cases: ["C130", "C131", "C132", "C133"],
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await enter(page, "/m", "等你");
    const navigation = page.getByRole("navigation", { name: "主要导航" });
    await expect(navigation.getByRole("link")).toHaveText(["待处理", "工作", "资料", "用户中心"]);
    await checkpoint(page, testInfo, timeline, {
      case_id: "C130", step: "mobile-generic-shell", visible: "手机保留待处理、工作、轻量资料和用户中心四个产品入口。",
      authority: { principal: persona.user, routes: ["/m", "/m/work", "/m/library", "/m/user"] }, founder_review: "入口是否少而清楚",
    });
    await page.goto("/m/chat");
    await expect(page).toHaveURL(/\/m$/);
    await expect(page.getByRole("heading", { level: 1, name: "等你" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Agent", exact: true })).toHaveCount(0);
    await checkpoint(page, testInfo, timeline, {
      case_id: "C131", step: "mobile-retired-agent-link", visible: "旧的手机 Agent 地址回到等你，没有 Agent 观察面。",
      authority: { native_turn_started: false, route: "/m" }, founder_review: "旧链接是否不会落到空白页",
    });
    await page.reload();
    await expect(page).toHaveURL(/\/m$/);
    await expect(navigation.getByRole("link")).toHaveText(["待处理", "工作", "资料", "用户中心"]);
    await checkpoint(page, testInfo, timeline, {
      case_id: "C132", step: "mobile-reload-keeps-four-entries", visible: "刷新后仍在待处理，仍只有四个轻量入口，不创建任何会话。",
      authority: { session_created: false }, founder_review: "是否没有固定 Agent 会话副作用",
    });
    await expect(page.getByRole("button", { name: /发送|停止|按住说话/ })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    await navigation.getByRole("link", { name: /工作/ }).click();
    await expect(page).toHaveURL(/\/m\/work$/);
    await navigation.getByRole("link", { name: "待处理", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: "等你" })).toBeVisible();
    await checkpoint(page, testInfo, timeline, {
      case_id: "C133", step: "mobile-no-native-media-controls", visible: "无原生语音/发送/停止控件，390px 下工作与待处理之间来回导航。",
      authority: { native_media: false, viewport: "390x844" }, founder_review: "是否没有无效控件或横向溢出",
    });
    // No native turn, Agent wake or lease control may be sent from the mobile observation surface.
    expect(transport.filter((entry) => entry.method === "POST" && (entry.path.startsWith("/v1/work/lease/")
      || entry.path === "/v1/work/agents/ping" || entry.path === "/v1/work/dispatch/pause"
      || entry.path === "/v1/sessions" || entry.path.startsWith("/v1/sessions/")))).toEqual([]);
  } finally {
    await attachJourneyEvidence(testInfo, "J14", mode, timeline, transport);
  }
});
