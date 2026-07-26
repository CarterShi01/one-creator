/**
 * gateway 配置 —— 全部经环境变量,**不读文件**。
 *
 * ★ ADR 0072 的关键:隧道对代码是透明的,本地与生产的唯一差别是 `OC_BRAIN_URL`:
 *     本地 mock  http://127.0.0.1:8932
 *     生产 tailnet http://100.80.85.62:8932
 *   所以本地跑通 = 业务逻辑跑通,部署时剩下的只有网络可达性。
 */
export interface GatewayConfig {
  port: number;
  host: string;
  /** 私域 brain-mcp 的根(隧道另一端)。既是转发目标,也是准入清单的来源(`GET /admission`)。 */
  brainUrl: string;
  /** 本地明文 token(留空 = 开发模式不设防;公网部署必须设)。 */
  accessTokens: string[];
  /** token → 手身份 的映射,形如 `tok1:cc-mac,tok2:codex-win`。缺省用 token hash 前 8 位。 */
  handMap: Map<string, string>;
  /**
   * 本机调试用:**显式**关掉准入。只认恰好等于 `"1"`。
   *
   * 为什么需要一个显式开关,而不是"没配 token 就算开发模式":
   * 本服务默认绑 0.0.0.0、且背后就是私域大脑的全量读写。隐式全开意味着
   * **少配一个环境变量 = 公网匿名可写真相源** —— 这种默认不能存在。
   */
  devOpen: boolean;
  /** 上游超时(毫秒)。 */
  timeoutMs: number;
}

function list(v: string | undefined): string[] {
  return (v ?? "").split(",").map((s) => s.trim()).filter(Boolean);
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): GatewayConfig {
  const handMap = new Map<string, string>();
  for (const pair of list(env.OC_HAND_MAP)) {
    const i = pair.indexOf(":");
    if (i > 0) handMap.set(pair.slice(0, i).trim(), pair.slice(i + 1).trim());
  }
  return {
    port: Number(env.OC_GATEWAY_PORT ?? 8790),
    host: env.OC_GATEWAY_HOST ?? "0.0.0.0",
    brainUrl: (env.OC_BRAIN_URL ?? "http://127.0.0.1:8932").replace(/\/+$/, ""),
    accessTokens: list(env.OC_ACCESS_TOKENS),
    handMap,
    devOpen: env.OC_GATEWAY_DEV_OPEN === "1",
    timeoutMs: Number(env.OC_GATEWAY_TIMEOUT_MS ?? 120_000),
  };
}

export const config = loadConfig();
