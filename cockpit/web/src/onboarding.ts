/**
 * Onboarding content: a getting-started path for anyone other than the founder.
 *
 * Why this is a standalone tab rather than folded into project/team/infra:
 * those three are truth domains — a live projection fetched through the
 * tunnel, exception-first, badged — while this page is a path, unchanged
 * by the snapshot and never carrying a "N need your attention" count.
 * Mixing it in would corrupt what a domain badge means, which answers only
 * "how many need you."
 *
 * This is static content, not a projection — a deliberate, acknowledged,
 * temporary compromise against the projection-only rule: the source of
 * truth for this onboarding path is the repo's own docs, and there is no
 * live route serving it yet. So every section is written to explain why
 * rather than only how — commands go stale, reasons don't. Once the
 * backend exposes this as a read-only route, this file can simply be deleted.
 *
 * Current baseline this reflects: cross-domain traffic routes through a
 * tailnet tunnel, with hands never joining the tailnet directly; the
 * hand-facing tool surface; the project declaration layer; and the client
 * plus bundle distribution mechanism.
 *
 * Writing discipline, the same one applied to the panel: no fake buttons.
 * Anything not yet possible or not yet finished is stated plainly under
 * its own boundaries section, never presented as if it works — letting
 * someone spend half an hour on a dead-end path costs far more than
 * saying so upfront.
 */

export type GuideBlock =
  | { kind: "text"; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "code"; code: string }
  | { kind: "warn"; text: string };

export interface GuideSection {
  id: string;
  /** The step number shown on the left; a dash means this isn't a step,
  it's a boundaries note. */
  step: string;
  title: string;
  /** One line explaining why this step exists, not what to do. */
  why: string;
  blocks: GuideBlock[];
}

export const GUIDE_INTRO =
  "把**你自己机器上的 Claude Code / Codex** 接上这个脑:两条命令,**不 clone 任何仓库、不进 tailnet**。接完你就有卡可领、有记忆可查、学到的能沉淀回来。";

export const GUIDE: GuideSection[] = [
  {
    id: "prereq",
    step: "0",
    title: "先要到这两样",
    why: "它们卡在信任边界上,自助不了;其余一切都能从脑自动拉下来。",
    blocks: [
      {
        kind: "list",
        items: [
          "**OC 公网网关**—— 同时转发 Contexture MCP 与 Distribution 安装包",
          "**准入 token**(下文 `$OC_TOKEN`)—— 由 Distribution 签发,明文只出现一次",
        ],
      },
      {
        kind: "code",
        code: `export OC_APP_MCP_URL=https://mcp.enjoyapier.cloud
export OC_DISTRIBUTION_URL=https://mcp.enjoyapier.cloud
export OC_TOKEN=<创始人给你的准入 token>`,
      },
      {
        kind: "text",
        text: "你连的始终是公网网关。网关先校 token、再按路径白名单分别转给私域 OC App 与 Distribution；两者都不直接暴露在公网。",
      },
      {
        kind: "text",
        text: "**不用 tailnet 邀请,也不用 repo 权限**:跨域主路是隧道,tailnet 只存在于「网关 ↔ 私域服务」那一段；装备从 Distribution 拉取,不是 clone。",
      },
      {
        kind: "text",
        text: "token 明文**只在生成那一刻存在**,私域只留 sha256。丢了找不回,只能请创始人吊销重发;吊销后最坏 60 秒即失效。",
      },
    ],
  },

  {
    id: "install",
    step: "1",
    title: "装",
    why: "`oc` 是你唯一要碰的命令。它只**检测**你的手、绝不搬运凭证 —— 搬凭证是封号线。",
    blocks: [
      { kind: "text", text: "前提:你自己的 Claude Code 或 Codex 已装好并登录。" },
      {
        kind: "code",
        code: `curl -fsSL -H "Authorization: Bearer $OC_TOKEN" $OC_DISTRIBUTION_URL/oc | sh`,
      },
      {
        kind: "text",
        text: "一行落到 `~/.local/bin/oc`。网关会把 Contexture 与 Distribution 地址烙进脚本；`OC_TOKEN` 要留在 shell profile 里，`join` / `sync` / `doctor` 都要带它。",
      },
      {
        kind: "warn",
        text: "没带 `Authorization` 会直接 **401** —— 那是网关在尽职,不是地址错。报 401 先查 `OC_TOKEN` 是否已 export、是否已被吊销。",
      },
    ],
  },

  {
    id: "join",
    step: "2",
    title: "接",
    why: "接入的判据是项目目录里的**锚**,不是目录名。没锚的目录 OC 完全静默 —— 和原生 Claude Code 一模一样,不会污染你别的项目。",
    blocks: [
      {
        kind: "code",
        code: `cd <你的项目目录>
oc join        # slug 默认取目录名
oc doctor      # 全绿再往下`,
      },
      {
        kind: "text",
        text: "`join` 会:拉装备(四条命令 / 角色 / hooks / MCP 注册)→ 建 `.oc/project` 锚 → 在脑侧登记项目与看板。声明变了跑 `oc sync`,想看哪儿不对跑 `oc doctor`。",
      },
      {
        kind: "text",
        text: "装下来的东西**不要手改**,`sync` 会覆盖 —— 它们是从 repo 声明编译出来的投影。",
      },
      {
        kind: "text",
        text: "`join` 会顺手把 OC App MCP 注册到你的手上,端点写的就是公网网关、并带上你的准入头。`oc doctor` 会当场探活 —— **注册了个连不上的端点会当场喊出来,不会假 ✅**。",
      },
    ],
  },

  {
    id: "surface",
    step: "3",
    title: "用:四条斜杠命令",
    why: "这四条就是你跟脑打交道的**全部入口**。`work_next` / `run_id` / squad 那些是手内部的机制,不用你记、也不该出现在你面前。",
    blocks: [
      {
        kind: "list",
        items: [
          "`/work` —— 领脑派给你的卡 → 干 → 交回进度(`/work plan <目标>` 把目标拆成卡落到看板)",
          "`/team` —— 看 / 问「这活该谁干」;`/team enable <资源>` 给这只手配能力,**同会话即时生效**",
          "`/learn` —— 把这次学到的沉淀回脑;换机、换会话、换一只手都还在",
          "`/brain` —— 只读手册:这只手被加了什么、怎么用、去哪操作",
        ],
      },
      {
        kind: "text",
        text: "**第一次就敲** `/brain` —— 它是自助上手入口,会照着你当前真实加载的工具面讲,不背旧值。",
      },
      {
        kind: "text",
        text: "两条底线心里有数就行:① **看板只有脑能改**,你这只手只报「干完了 / 卡住了」,所以多手并行也乱不了;② 会改东西、对外、花钱的动作走安全门,**撞门会停下来等你点头**。",
      },
      {
        kind: "text",
        text: "干活默认**不上板**:单人、当场、一气呵成的活直接聊就行。只有跨边界(跨时间 / 跨手 / 要人看见)才值得付上板的协调成本。",
      },      {
        kind: "warn",
        text: "Claude Code 别用 `--dangerously-skip-permissions` —— Hermes 会直接杀进程。要放权就显式列:`--allowedTools \"Read,Edit,Bash\"`。",
      },    ],
  },

  {
    id: "scope",
    step: "4",
    title: "你这只手看得见什么",
    why: "先知道边界,才不会把「调不到」当成「配错了」。",
    blocks: [
      {
        kind: "text",
        text: "大脑有两个面:**打工面**(只有执行 + 只读:领卡干卡、查记忆 / 笔记 / **自己的**卡、只读团队咨询)与**座舱面**(多出整板视野、team 写、看板原语)。ADR-0011/0041 把它们分开,是为了“少一份全局视野就少一次自作主张的越权”。",
      },
      {
        kind: "text",
        text: "在打工面上跑 `/work plan`、`/team discuss` 会如实回你「不在本面」—— 那是设计,不是配漏了。",
      },
      {
        kind: "warn",
        text: "公网网关目前转的是**座舱面**且未收窄工具集(ADR-0072 ③,创始人裁定先全开)。你从公网可能看到全部工具 —— **能看见不等于该调用**。每一次调用都带着你的手名在私域留审计。",
      },
    ],
  },

  {
    id: "project",
    step: "5",
    title: "开一条新线",
    why: "一切皆项目 —— 记忆按它分区、卡按它归属、派活按它路由。个人成长、笔记、创业在这里是平级的。",
    blocks: [
      {
        kind: "text",
        text: "**新项目 = 在新目录里再跑一次** `oc join <slug>`。锚、脑侧登记、看板都会一并建好,不用申请、不用等人。",
      },
      {
        kind: "text",
        text: "要让它进**派活路由**(大脑读描述决定找谁),还需要创始人在 `oc_app/domains/project/infrastructure/declaration_data/<slug>.yaml` 里补一条声明 —— 那是治理层,走 PR + CI。",
      },
      {
        kind: "warn",
        text: "声明里的 `exposure: public` 是**单向门**:内容一旦上了公网,在 git 里改回 private 也召不回来。",
      },
    ],
  },

  {
    id: "limits",
    step: "—",
    title: "边界:这些你现在做不了",
    why: "写出来是为了让你**不用去试**。做不到的事被含糊掉,试半天才发现,比直说贵得多。",
    blocks: [
      { kind: "text", text: "**权限外**(找创始人):" },
      {
        kind: "list",
        items: [
          "改 `team/core/` —— 团队治理走 roster + CI",
          "生成 / 吊销准入 token(私域 `dumper/admission.py`)",
          "在这块面板上执行看板动作 —— 面板只给 `action_ref` 指路,动作在私域控制面做",
        ],
      },
      { kind: "text", text: "**还没做好**(别照着规划文档配):" },
      {
        kind: "list",
        items: [
          "`oc` 不带准入头 → 经公网网关的 bundle 拉取会 401(见第 2 步)",
          "公网侧没有 squad 资源门:bundle 是全量下发,运行期收窄**只在私域生效**",
          "`/bundle/` 白名单目前只有 `cc` 与 `codex`;别的手还没有物化适配器",
          "没有退出动词(`oc leave` 尚未实现)—— 要抹掉本机的 OC 痕迹得跑 `e2e/scenarios/lib/wipe.sh`",
          "私域不可达 = 公网面板与手面**完全不可用**,没有降级缓存(ADR-0072 自觉接受的代价)",
        ],
      },
    ],
  },
];
