/**
 * Onboarding content: a getting-started path for anyone other than the founder.
 *
 * Why this is a standalone tab rather than folded into project/team/infra:
 * those three are truth domains — a live projection fetched through the
 * tunnel, exception-first, badged — while this page is a path, unchanged
 * by the page and never carrying a "N need your attention" count.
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
          "**OC 公网网关**—— 转发 OC App 的 MCP 与 REST 单门面",
          "**准入 token**(下文 `$OC_TOKEN`)—— 由 Account 签发,明文只出现一次",
        ],
      },
      {
        kind: "code",
        code: `export OC_APP_BASE_URL=https://mcp.enjoyapier.cloud
export OC_TOKEN=<创始人给你的准入 token>`,
      },
      {
        kind: "text",
        text: "你连的始终是公网网关。网关先校 token，再按路径白名单转给唯一 OC App；内部域不直接暴露。",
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
    why: "这是你唯一一次感知 OC Client。它只检测你的 Hand、绝不搬运 Claude/Codex 登录凭证。",
    blocks: [
      { kind: "text", text: "前提:你自己的 Claude Code 或 Codex 已装好并登录。" },
      {
        kind: "code",
        code: `curl -fsSL https://<你的 OC App>/v1/bootstrap/oc | bash`,
      },
      {
        kind: "text",
        text: "同一次 bootstrap 会登录 OC、安装 Client、检测并注册本机 Hand。它把 endpoint 与独立 credential 放进 Client 私有状态，不改 shell profile，也不用 export Token。",
      },
      {
        kind: "warn",
        text: "安装完成后重开 Agent。以后检查、升级或修复都在 Agent 内运行 `/oc`，不用再打开本地 CLI。",
      },
    ],
  },

  {
    id: "adopt",
    step: "2",
    title: "接",
    why: "接入的判据是项目目录里的**锚**,不是目录名。没锚的目录 OC 完全静默 —— 和原生 Claude Code 一模一样,不会污染你别的项目。",
    blocks: [
      {
        kind: "code",
        code: `cd <你的项目目录>
打开 Claude Code 或 Codex
运行 /adopt`,
      },
      {
        kind: "text",
        text: "`/adopt` 会扫描只属于当前目录的历史 Session，与已有 Area/Goal/Project/Intent/WorkItem 对账，先把完整变更预演给你；只有确认后才创建并绑定项目。",
      },
      {
        kind: "text",
        text: "已有中央 Project 时可在 Agent 内运行 `/project bind <slug>`；绑定漂移用 `/project sync`。两条路径和 `/adopt` 使用同一个受回执保护的落盘链。",
      },
      {
        kind: "text",
        text: "`.oc/project` 是目录身份锚，`.oc/project.json` 只是可重建缓存。Agent 会管理它们；不要手工编辑。",
      },
    ],
  },

  {
    id: "surface",
    step: "3",
    title: "用:从业务入口开始",
    why: "这些入口直接对应你要做的事。`work_next` / `run_id` / squad 那些是手内部的机制,不用你记、也不该出现在你面前。Architecture/Brain 全景入口当前暂停。",
    blocks: [
      {
        kind: "list",
        items: [
          "`/work` —— 领脑派给你的卡 → 干 → 交回进度(`/work plan <目标>` 把目标拆成卡落到看板)",
          "`/team` —— 看 / 问「这活该谁干」;`/team enable <资源>` 给这只手配能力,**同会话即时生效**",
          "`/learn` —— 把这次学到的沉淀回脑;换机、换会话、换一只手都还在",
          "`/oc status` —— 只检查本机 OC Client 是否接入正常",
        ],
      },
      {
        kind: "text",
        text: "接入页就是当前上手真相。装好后按意图选择 `/work`、`/team` 或 `/learn`;本轮不提供 `/brain` 架构全景入口。",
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
        text: "进入新目录后在 Agent 内运行 `/adopt`，让它从已有工作重建并 review 后创建；若不需要历史接管，运行 `/project new …`，确认草案后再 `/project bind <slug>`。",
      },
      {
        kind: "text",
        text: "要让它进**派活路由**(大脑读描述决定找谁),还需要创始人在 `oc_app/modules/project/adapters/declarations/data/<slug>.yaml` 里补一条声明 —— 那是治理层,走 PR + CI。",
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
          "改 `oc_app/capabilities/team/` —— 团队治理走 roster + CI",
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
          "没有退出动词(`oc leave` 尚未实现)—— 要抹掉本机的 OC 痕迹得跑 `e2e/journeys/lib/wipe.sh`",
          "私域不可达 = 公网面板与手面**完全不可用**,没有降级缓存(ADR-0072 自觉接受的代价)",
        ],
      },
    ],
  },
];
