/**
 * gateway 配置 —— 全部经环境变量,**不读文件**。
 *
 * ★ ADR 0072 的关键:隧道对代码是透明的,本地与生产的唯一差别是 `OC_BRAIN_URL`:
 *     本地 mock  http://127.0.0.1:8932
 *     生产 tailnet http://<brain 的 tailnet IP>:8932
 *   所以本地跑通 = 业务逻辑跑通,部署时剩下的只有网络可达性。
 *
 *   ⚠️ 这里**不写真 IP**(CLAUDE.md 铁律,见 memory `dont-commit-ips-acl-to-git`;
 *   真值在 gitignored 的 `docs/core-zone-firewall-baseline.local.md`)。
 *   本文件会被发布到公网镜像仓,而 **git 历史抹不掉** —— 写进去就只能靠轮换补救。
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
   * 本网关对外的**公网基址**,如 `https://mcp.enjoyapier.cloud`。留空则不声明。
   *
   * 用途只有一个:大脑的 `GET /oc` 会把“自身地址”烙进装机脚本,手据此得到 `OC_BRAIN` 默认值。
   * 网关转发时会剔掉 Host(逐跳头),大脑看到的是 tailnet 地址 —— 烙出来的脚本对
   * 公网的手**根本连不上**。所以必须由网关告诉大脑“对外应该写谁”。
   *
   * 为什么不直接转发客户端的 Host:那等于**让请求方决定烙什么地址**。
   * 一个 `Host: evil.example` 就能让大脑产出指向别处的安装脚本。配置驱动 = 不可伪造。
   */
  publicBase: string;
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
    publicBase: (env.OC_GATEWAY_PUBLIC_URL ?? "").replace(/\/+$/, ""),
    devOpen: env.OC_GATEWAY_DEV_OPEN === "1",
    timeoutMs: Number(env.OC_GATEWAY_TIMEOUT_MS ?? 120_000),
  };
}

export const config = loadConfig();
