import { generateKeyPairSync } from "node:crypto";
import { defineConfig, devices } from "@playwright/test";

const useSystemEdge = !process.env.CI && process.platform === "win32";
const browser = useSystemEdge
  ? { ...devices["Desktop Edge"], channel: "msedge" as const }
  : { ...devices["Desktop Chrome"] };
const portOffset = Number.parseInt(process.env.OC_PLAYWRIGHT_PORT_OFFSET ?? "0", 10);
if (!Number.isInteger(portOffset) || portOffset < 0 || portOffset > 10_000) {
  throw new Error("OC_PLAYWRIGHT_PORT_OFFSET must be an integer between 0 and 10000");
}
const webPort = 5199 + portOffset;
const panelPort = 5202 + portOffset;
const backendPort = 5203 + portOffset;
const loginMode = process.env.OC_UI_CONTRACT_LOGIN_MODE === "partner" ? "partner" : "bypass";
const workbenchSso = process.env.OC_UI_CONTRACT_WORKBENCH_SSO === "1";
const oidcPrivateKey = workbenchSso
  ? Buffer.from(generateKeyPairSync("rsa", { modulusLength: 2048 }).privateKey
    .export({ format: "pem", type: "pkcs8" }))
    .toString("base64")
  : "";

/**
 * 视觉/布局回归门禁(P3)。
 *
 * ## 为什么这件事排在最后但优先级不低
 * P0 那个"左栏盖住整个甲板"的 bug,不是写错了 CSS,是**没人在 979px 打开过页面**。
 * index.css 里每个数值都配了三行注释解释为什么是这个值 —— 论证很足,验证是零。
 * 断点降级这种东西恰恰是"平时看不见、一看见就是全坏"的:
 * 谁都不会每天故意把窗口拖窄,所以它必须由机器每次替你拖一遍。
 *
 * ## 为什么用系统 Edge 而不是 `playwright install`
 * Windows 本地用系统 Edge，Linux/macOS 与 CI 用 Playwright Chromium。不能把
 * “非 CI”当成“Windows”——那会在 Linux 开发机上硬找 `/opt/microsoft/msedge`，
 * 让整套测试在 4ms 内假失败。
 *
 * ## 确定性
 * · 本地 Mock OC App → Panel → Vite 走与生产一致的页面资源 API；
 * · 截图时 mask 掉状态芯片与趋势线 —— 它们含"19 小时前"这种随时间漂的文本,
 *   不 mask 的话每天都会红,而每天都红的门禁等于没有门禁。
 */
export default defineConfig({
  testDir: "./ui-contract",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",

  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    // 失败才留痕:平时留 trace 会让本地跑一次就攒出几百 MB
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },

  projects: [
    {
      name: useSystemEdge ? "edge" : "chromium",
      use: browser,
    },
  ],

  webServer: [
    {
      command: "node ui-contract/mock-partner-backend.mjs",
      url: `http://127.0.0.1:${backendPort}/health`,
      reuseExistingServer: false,
      env: { OC_MOCK_BACKEND_PORT: String(backendPort), OC_MOCK_DATASET: "rich" },
    },
    {
      command: "npm --prefix ../panel run build && node ../panel/dist/panel/src/server.js",
      url: `http://127.0.0.1:${panelPort}/api/health`,
      reuseExistingServer: false,
      env: {
        OC_PANEL_HOST: "127.0.0.1",
        OC_PANEL_PORT: String(panelPort),
        OC_APP_BASE_URL: `http://127.0.0.1:${backendPort}`,
        OC_LOGIN_BYPASS: loginMode === "bypass" ? "1" : "0",
        OC_LOGIN_BYPASS_PRINCIPAL_TOKEN: "oc1.alice",
        OC_COOKIE_SECURE: "0",
        ...(workbenchSso ? {
          OC_OIDC_PROVIDER_ENABLED: "1",
          OC_OIDC_ISSUER: `http://127.0.0.1:${panelPort}/api/oidc`,
          OC_OMNIGENT_OIDC_CLIENT_ID: "omnigent-ui-contract",
          OC_OMNIGENT_OIDC_CLIENT_SECRET: "synthetic-ui-contract-secret-32-characters",
          OC_OMNIGENT_OIDC_REDIRECT_URI: "https://runtime.example.test/auth/callback",
          OC_OIDC_SIGNING_PRIVATE_KEY_B64: oidcPrivateKey,
          OC_OIDC_IDENTITY_DOMAIN: "accounts.one-creator.test",
          OC_OMNIGENT_WORKBENCH_URL: "https://runtime.example.test/",
        } : {}),
      },
    },
    {
    // ① 单独的端口,免得跟开发者手里正开着的 5201 撞车;
    // ② `--host 127.0.0.1` 是必需的:Vite 默认绑 `localhost`,而 Windows 上
    //    localhost 常先解成 ::1 —— Playwright 去探 127.0.0.1 就一直探不活,超时 60s 后才报错,
    //    而报的是"webServer 启动超时",完全看不出是双栈问题。
    command: `npm run dev:vite -- --port ${webPort} --strictPort --host 127.0.0.1`,
    url: `http://127.0.0.1:${webPort}`,
    // 5199 是自动化专用端口。复用会把另一个 worktree 的旧 Vite 当成当前代码，
    // 产生“测试通过/失败但测的不是本树”这种最危险的假反馈；占用就显式失败。
    reuseExistingServer: false,
    timeout: 60_000,
    env: {
      VITE_OC_OFFLINE: loginMode === "bypass" ? "1" : "0",
      VITE_OMNIGENT_WORKBENCH_URL: "https://runtime.example.test/",
      VITE_OMNIGENT_SSO_ENABLED: workbenchSso ? "1" : "0",
      OC_API_ORIGIN: `http://127.0.0.1:${panelPort}`,
    },
    },
  ],

  expect: {
    toHaveScreenshot: {
      // 抗锯齿与字体微差在不同机器上必然有几十个像素的出入;
      // 阈值太严会让门禁变成噪声源,太松则漏掉真实回归。0.2% 是能抓住"一块面板错位"、
      // 又容得下"一个字的抗锯齿不同"的位置。
      maxDiffPixelRatio: 0.002,
    },
  },
});
