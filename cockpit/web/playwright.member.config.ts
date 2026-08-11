import { defineConfig, devices } from "@playwright/test";

/**
 * member(用户表背书)端到端配置 —— 实施计划 W0/W4/W5。
 *
 * 与 `playwright.partner.config.ts` 的关键差别只有一处:**不配 `OC_PARTNER_USERS`**。
 * 这是刻意的 —— 它证明新的那条腿(登录问大脑 + 授权项目来自声明层 members)
 * **不依赖 env 里那份副本**。若哪天有人把 env 那条腿删了,这份配置照样绿;
 * 若有人不小心让新腿去读 env,这份配置会立刻红。
 *
 * 端口另开一套(5418/5420/5422),好让两份 e2e 可以并排跑而不抢端口。
 */
const useSystemEdge = !process.env.CI && process.platform === "win32";
const browser = useSystemEdge
  ? { ...devices["Desktop Edge"], channel: "msedge" as const }
  : { ...devices["Desktop Chrome"] };

export default defineConfig({
  testDir: "./e2e",
  testMatch: "member.spec.ts",
  fullyParallel: false,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5418",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: useSystemEdge ? "edge" : "chromium", use: browser }],
  webServer: [
    {
      command: "node e2e/mock-partner-brain.mjs",
      url: "http://127.0.0.1:5422/health",
      reuseExistingServer: false,
      env: { OC_MOCK_BRAIN_PORT: "5422" },
    },
    {
      command: "npm --prefix ../panel run build && node ../panel/dist/panel/src/server.js",
      url: "http://127.0.0.1:5420/api/health",
      reuseExistingServer: false,
      env: {
        OC_PANEL_PORT: "5420",
        OC_BRAIN_URL: "http://127.0.0.1:5422",
        // ★ 刻意**不配** OC_PARTNER_USERS —— 见文件头。
        //   但仍要配一个 founder 口令,否则 `principalLoginEnabled` 为假 = 登录整条腿关掉,
        //   而我们要测的恰恰是"登录开着、但走的是用户表那条"。
        OC_LOGIN_USER: "founder",
        OC_LOGIN_PASSWORD: "founder-e2e-password",
        OC_SESSION_SECRET: "member-e2e-session-secret",
        OC_COOKIE_SECURE: "0",
        OC_PANEL_PUBLIC_URL: "http://127.0.0.1:5420",
      },
    },
    {
      command: "npm run dev:vite -- --port 5418 --strictPort --host 127.0.0.1",
      url: "http://127.0.0.1:5418",
      reuseExistingServer: false,
      env: { VITE_OC_OFFLINE: "0", OC_API_ORIGIN: "http://127.0.0.1:5420" },
    },
  ],
});
