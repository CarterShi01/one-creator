/**
 * Onboarding content for every active OC collaborator.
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
  "登录 Cockpit 后，在上面的**我的手**添加一台机器并粘贴一次安装命令。**不 clone 仓库、不进 tailnet、也不用找 Founder 要 token**；接好后即可领卡、查记忆并沉淀经验。";

export const GUIDE: GuideSection[] = [
  {
    id: "prereq",
    step: "0",
    title: "确认自己的账号",
    why: "Founder 只负责邀请和能力配置；开始使用后，登录、设备和日常操作都由你自己完成。",
    blocks: [
      {
        kind: "list",
        items: [
          "在“我的能力”查看当前已生效的能力；三人默认都是完整协作者",
          "在本页“我的手”管理自己的设备；每台设备都明确归属于你的账号",
          "业务数据在当前三人阶段统一共享，不需要等人分配 Project",
        ],
      },
      {
        kind: "text",
        text: "设备连接仍通过 OC 公网网关进入，内部服务不会直接暴露；身份和能力来自你的 Account，而不是一把无归属的共享 token。",
      },
      {
        kind: "text",
        text: "**不用 tailnet 邀请,也不用 repo 权限**:跨域主路是隧道,tailnet 只存在于「网关 ↔ 私域服务」那一段；装备从 Distribution 拉取,不是 clone。",
      },
      {
        kind: "text",
        text: "设备安装命令中的凭据明文**只显示一次**。若丢失，直接在“我的手”撤销并重新添加，无需 Founder 介入；撤销最迟 60 秒完全生效。",
      },
    ],
  },

  {
    id: "install",
    step: "1",
    title: "装",
    why: "“我的手”会为当前账号生成一次性安装命令；它只检测 Hand，绝不搬运 Claude/Codex 登录凭证。",
    blocks: [
      { kind: "text", text: "前提:你自己的 Claude Code 或 Codex 已装好并登录。" },
      {
        kind: "text",
        text: "先在上面的“我的手”填写机器名和引擎，点击“添加一台机器”，再到目标机器粘贴页面生成的命令。同一次 bootstrap 会登录 OC、安装 Client、检测并注册本机 Hand。",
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
        text: "`/adopt` 会扫描只属于当前目录的历史 Session，与已有 Area/Goal/Project/Intent/Task 对账，先把完整变更预演给你；只有确认后才创建并绑定项目。",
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
    why: "这些入口直接对应你要做的事。`run_id`、Lane 等内部引用不用记；自动领取范围在运行中心统一管理。Architecture/Brain 全景入口当前暂停。",
    blocks: [
      {
        kind: "list",
        items: [
          "`/work` —— 领脑派给你的卡 → 干 → 交回进度(`/work plan <目标>` 把目标拆成卡落到看板)",
          "`/team` —— 查看团队、咨询「这活该谁干」；自动领取规则在运行中心设置",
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
      { kind: "text", text: "**账号治理**(由 Founder 在成员与权限页面处理):" },
      {
        kind: "list",
        items: [
          "改 `oc_app/capabilities/team/` —— 团队治理走 roster + CI",
          "邀请、停用账号或调整能力；自己的设备由本人在“我的手”管理",
          "在这块面板上执行看板动作 —— 面板只给 `action_ref` 指路,动作在私域控制面做",
        ],
      },
      { kind: "text", text: "**还没做好**(别照着规划文档配):" },
      {
        kind: "list",
        items: [
          "安装命令已内含短暂的设备接入凭据，不要手工拆出或长期保存",
          "旧 Squad 资源门已退役；Profile 由 OC App live 提供，自动领取由 Project Automation Policy 收窄",
          "`/bundle/` 白名单目前只有 `cc` 与 `codex`;别的手还没有物化适配器",
          "客户端身份切换或卸载应使用当前 Distribution 安装器管理的本机配置，不依赖测试脚本",
          "私域不可达 = 公网面板与手面**完全不可用**,没有降级缓存(ADR-0072 自觉接受的代价)",
        ],
      },
    ],
  },
];
