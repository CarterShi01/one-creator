/**
 * 面板服务配置 —— 全部经环境变量,**任何密钥都不进仓库**。
 *
 * 这台机是公网机(ADR 0062/0063):它不持任何私域凭据、不连私域。
 * 它只碰两样东西:bus 的本地 checkout(经 repo 级 deploy key,PLAN §7.5)、公网 LLM。
 */

function env(name: string, fallback?: string): string {
  const v = process.env[name] ?? fallback;
  if (v === undefined) throw new Error(`缺少必需的环境变量 ${name}`);
  return v;
}

export const config = {
  port: Number(process.env.OC_API_PORT ?? 8787),

  /** bus 仓库的本地 checkout 目录(oc-cockpit-bus)。状态流读 brain 分支,意图流写 cockpit 分支。 */
  busDir: env("OC_BUS_DIR", "../oc-cockpit-bus"),

  /** 状态流快照相对 busDir 的路径(PLAN §4.1)。 */
  snapshotPath: process.env.OC_SNAPSHOT_PATH ?? "brain/latest.json",

  /** 意图队列相对 busDir 的路径(PLAN §4.2)。 */
  pendingPath: process.env.OC_PENDING_PATH ?? "cockpit/pending.json",

  /**
   * 应用层准入(ADR 0066):替代 tailnet 原本提供的网络层准入。
   * 留空 = 不设防,**只允许在本机开发时如此**;公网部署必须设。
   */
  accessTokens: (process.env.OC_ACCESS_TOKENS ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean),

  /**
   * bot 底座(PLAN §5):**只吃 bus 快照 + 公网就近调用的 LLM**,不复用 Hermes persona、
   * 不回连私域(ADR 0063)。默认走腾讯 LKEAP 的 OpenAI 兼容端点 —— 与 one-creator
   * `external/router/cli-proxy-api/config.example.yaml` 里 `tencent-lkeap` 同一个后端。
   */
  llm: {
    baseUrl: process.env.OC_LLM_BASE_URL ?? "https://api.lkeap.cloud.tencent.com/plan/v3",
    apiKey: process.env.OC_LLM_API_KEY ?? "",
    model: process.env.OC_LLM_MODEL ?? "hy3-preview",
    timeoutMs: Number(process.env.OC_LLM_TIMEOUT_MS ?? 30000),
  },
};

export function isDev(): boolean {
  return config.accessTokens.length === 0;
}