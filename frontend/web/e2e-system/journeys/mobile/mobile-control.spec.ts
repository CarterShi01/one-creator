import { expect, test } from "@playwright/test";
import { attachJourneyEvidence, checkpoint, observeTransport, type JourneyCheckpoint, type TransportEntry } from "../../support/evidence";
import { journey } from "../../support/metadata";
import { enter, mode, persona } from "../../support/persona";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

test("J14 手机消息、外部 Agent 与进行中保留通用产品边界", journey({
  id: "J14", area: "mobile", risk: "critical", cases: ["C130", "C131", "C132", "C133"],
}), async ({ page }, testInfo) => {
  const timeline: JourneyCheckpoint[] = [];
  const transport: TransportEntry[] = [];
  observeTransport(page, transport);
  try {
    await enter(page, "/m", "消息");
    const navigation = page.getByRole("navigation", { name: "Mobile Next 导航" });
    await expect(navigation.getByRole("link")).toHaveText(["收件消息", "能力Agent", "Root进行中"]);
    await checkpoint(page, testInfo, timeline, {
      case_id: "C130", step: "mobile-generic-shell", visible: "手机使用消息、Agent 能力与进行中三个入口。",
      authority: { principal: persona.user, routes: ["/m", "/m/chat", "/m/work"] }, founder_review: "是否不再把产品入口标为专用聊天",
    });
    await navigation.getByRole("link", { name: /Agent/ }).click();
    await expect(page).toHaveURL(/\/m\/chat$/);
    const providers = page.getByRole("region", { name: "外部 Agent 能力", exact: true });
    await expect(providers).toContainText("此处只展示 Provider 上报事实");
    await expect(providers.getByRole("textbox")).toHaveCount(0);
    await checkpoint(page, testInfo, timeline, {
      case_id: "C131", step: "mobile-provider-observations", visible: "手机 Agent 入口只读取外部上报，不代发消息控制请求。",
      authority: { native_turn_started: false }, founder_review: "观察面是否与原生执行分离",
    });
    await page.reload();
    await expect(providers).toBeVisible();
    await expect(providers.getByRole("link", { name: "查看 Agent 接入" })).toHaveAttribute("href", "/cockpit?v=agent&agent_view=connections");
    await checkpoint(page, testInfo, timeline, {
      case_id: "C132", step: "mobile-provider-refresh-and-admission-link", visible: "刷新保持通用观察面，并提供公共接入页链接，不暗中创建共享 Session。",
      authority: { session_created: false, admission: "generic-provider" }, founder_review: "是否没有固定 Agent 会话副作用",
    });
    await expect(providers.getByRole("button", { name: /发送|停止|按住说话/ })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    await navigation.getByRole("link", { name: /消息/ }).click();
    await expect(page.getByRole("heading", { level: 1, name: "消息" })).toBeVisible();
    await checkpoint(page, testInfo, timeline, {
      case_id: "C133", step: "mobile-no-native-media-controls", visible: "无原生语音/发送/停止控件，390px 可返回消息。",
      authority: { native_media: false, viewport: "390x844" }, founder_review: "是否没有无效控件或横向溢出",
    });
    // No native turn, Session start or execution control may be sent from the mobile observation surface.
    expect(transport.filter((entry) => entry.method === "POST" && (entry.path === "/v1/runtime-session/start"
      || entry.path.startsWith("/v1/hands/task-sessions/") || entry.path.startsWith("/v1/work/execution-")
      || entry.path === "/v1/sessions" || entry.path.startsWith("/v1/sessions/")))).toEqual([]);
  } finally {
    await attachJourneyEvidence(testInfo, "J14", mode, timeline, transport);
  }
});
