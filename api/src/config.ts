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
    /**
     * 默认后端 = 腾讯 tokenhub 的 OpenAI 兼容层(2026-07-26 实测端到端跑通)。
     *
     * 为什么不跟私域 router 的那条:私域 `external/router/cli-proxy-api` 走
     * `api.lkeap.cloud.tencent.com/plan/v3` + `hy3-preview`,但那把 key 的 token plan
     * 已耗尽;而这台是**公网机、持自己的 key**(ADR 0063:bot 不回连私域,自然也不共用私域凭据),
     * 本就没有必须跟私域同源的理由 —— 谁通用谁。
     *
     * 换后端只改环境变量:兼容层返回标准 `choices[0].message.content`,`ask.ts` 零改动。
     * 已实测同样零改动可切:Anthropic(`https://api.anthropic.com/v1`)。
     *
     * ⚠️ 模型名要用**上游真名**,别用 router 里的 alias(`tc-code` 之类只在 router 内部有效)。
     * 该端点 `/models` 可查:`hy3` / `hy3-preview` / `kimi-k3` / `glm-5.2` / `kimi-k2.7-code` …
     */
    baseUrl: process.env.OC_LLM_BASE_URL ?? "https://tokenhub.tencentmaas.com/v1",
    apiKey: process.env.OC_LLM_API_KEY ?? "",
    model: process.env.OC_LLM_MODEL ?? "hy3",
    timeoutMs: Number(process.env.OC_LLM_TIMEOUT_MS ?? 30000),

    /**
     * 问题长度上限:问题**原样拼进 prompt**,不设上限就等于让请求体大小直接变成账单。
     * 500 字够问任何一句"某某现在什么状态 / 去哪处理"(§3.4 bot 是导航,不是长文输入框)。
     */
    maxQuestionChars: Number(process.env.OC_LLM_MAX_QUESTION_CHARS ?? 500),

    /**
     * 答案长度上限:§3.4 的 bot 要"压到能决策为止"。长答案既费钱又反过来淹创始人的带宽,
     * 所以这个上限同时是**成本闸**和**设计约束**,不是两件事。
     */
    maxAnswerTokens: Number(process.env.OC_LLM_MAX_ANSWER_TOKENS ?? 700),

    /**
     * `/api/ask` 的配额(见 `quota.ts`)。这是这台公网机上**唯一会变成账单**的端点 ——
     * 只读端点被刷最多是流量,ask 被刷是钱。默认值按"一个创始人用"定,不是按多租户定。
     */
    quota: {
      perIdentityPerMinute: Number(process.env.OC_ASK_PER_MINUTE ?? 6),
      globalPerDay: Number(process.env.OC_ASK_PER_DAY ?? 300),
    },
  },
};

export function isDev(): boolean {
  return config.accessTokens.length === 0;
}