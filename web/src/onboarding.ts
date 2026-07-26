/**
 * 「接入」的内容 —— 给**创始人以外的人**看的上手路径。
 *
 * 为什么它单独成一个 tab,而不是塞进项目/团队/基建:
 * 那三个是**真相域**(投影 bus 的快照、异常优先、有徽标);这一页是**路径**,
 * 它不随快照变、也没有"需要你处理 N 条"。混进去会污染域徽标的语义
 * (`attention.ts` 说得很死:徽标只回答"有几条需要你")。
 *
 * ⚠️ **初版是静态的,不是投影**。它违反了"只投影不持真相"——这是自觉的临时妥协:
 * 上手路径的真相源是 one-creator 的 `docs/`,而 bus 的快照里目前没有这条流。
 * 所以每一段都尽量写**为什么**而不只是**怎么做** —— 命令会过期,理由不会。
 * 后续该由 dumper 把它作为一条投影推上来,那时删掉本文件即可。
 *
 * 写作纪律(与面板同一条):**不做假按钮**。做不了的事、还没做好的事,
 * 明写在"边界"里,不假装它可用 —— 让人照着一条走不通的路试半天,比直说更贵。
 */

export type GuideBlock =
  | { kind: "text"; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "code"; code: string }
  | { kind: "warn"; text: string };

export interface GuideSection {
  id: string;
  /** 左侧的步骤号。`—` 表示它不是一步,是边界说明。 */
  step: string;
  title: string;
  /** 一句话:这一步**为什么**存在。不是"做什么"。 */
  why: string;
  blocks: GuideBlock[];
}

export const GUIDE_INTRO =
  "你能看到这块面板,说明第一道门已经过了。下面这条路负责第二件事:让**你自己电脑上的 Codex / Claude Code** 接进这套体系,能领卡、能查记忆、能建项目。";

export const GUIDE: GuideSection[] = [
  {
    id: "prereq",
    step: "0",
    title: "先找创始人要这四样",
    why: "这四样都卡在信任边界上,不是流程繁琐 —— 它们**自助不了**,先要到手再往下走,否则第 1 步就会卡住。",
    blocks: [
      {
        kind: "list",
        items: [
          "**tailnet 邀请**(Tailscale)+ 大脑机的 tailnet IP(下文的 `OC_TS_IP`)",
          "**准入 token** —— 私域 `dumper/admission.py generate` 生成,明文只出现一次,拿到就存好",
          "**你的 role 名**(例:`dev-codex`)与要接的**看板 slug**",
          "`one-creator` repo 的读权限",
        ],
      },
      {
        kind: "text",
        text: "token 的明文**只在生成那一刻存在**:私域只留 sha256,公网侧拿到的也只是一堆 hash。所以它丢了不能找回,只能请创始人吊销重发。",
      },
    ],
  },

  {
    id: "hand",
    step: "1",
    title: "把手装上",
    why: "手是执行层,随时可换。所以这一步只做**物化**,不让你手写任何规则文件 —— 手写的东西一定会和 repo 漂移。",
    blocks: [
      { kind: "text", text: "**Codex(可自助)**" },
      {
        kind: "code",
        code: `mkdir -p ~/oc && cd ~/oc
git clone git@github.com:CarterShi01/one-creator.git && cd one-creator

# 物化工作模式:AGENTS.md + skills + MCP 注册,一次搞定
OC_TS_IP=<大脑机 tailnet IP> OC_BRAIN_PORT=8930 \\
  bash team/materialize/compile/codex/apply.sh`,
      },
      {
        kind: "text",
        text: "`apply.sh` 生成的东西**不要手改**:下次物化会覆盖。要改就回 `team/core/` 改声明,让它重新编译下来。",
      },
      { kind: "text", text: "**Claude Code(找创始人开)**" },
      {
        kind: "text",
        text: "它跑在中心 Hermes 容器里,不是你本机装的一份;凭据也在容器里(`hermes-home/claude-code/`)。你要做的只是确认自己有没有被开通。",
      },
      {
        kind: "warn",
        text: "别用 `--dangerously-skip-permissions` —— Hermes 会直接杀掉进程。要放权就显式列:`--allowedTools \"Read,Edit,Bash\"`。",
      },
    ],
  },

  {
    id: "mcp",
    step: "2",
    title: "接上 brain-mcp",
    why: "这是手和大脑之间**唯一**的线。接上之后你才有卡可领、有记忆可查;接不上就只能靠人转述,那等于没接入。",
    blocks: [
      {
        kind: "code",
        code: `codex mcp add brain-mcp --url http://$OC_TS_IP:8930/mcp

# 验:应当列出 9 个意图工具
codex mcp list && codex mcp get brain-mcp`,
      },
      {
        kind: "text",
        text: "**瘦手的 9 个工具**:`work_next` · `work_context` · `work_signal` · `work_alive` · `work_report` · `learn_deposit` · `recall_memory` · `recall_notebook` · `recall_board`",
      },
      {
        kind: "text",
        text: "看不到 `team_surface` / `team_commit` / `team_roster` 是**正常的**:那三个只在 cockpit 面(`:8932`)。瘦手对团队盘子失明是设计,不是你配漏了 —— 少一份全局视野,就少一次自作主张的越权。",
      },
      {
        kind: "warn",
        text: "认证目前**只有 tailnet 这层网络准入**,没有应用层 token。所以进不了 tailnet = 接不上 brain-mcp,没有绕路。",
      },
    ],
  },

  {
    id: "bundle",
    step: "3",
    title: "拉你自己的 team bundle",
    why: "bundle 里是 skills / profile / MCP 注册表 —— 思维资产本身。它不含密钥,但**不含密钥不等于可公开**,所以这条路必须带 token。",
    blocks: [
      { kind: "text", text: "这条走公网,**不需要进 tailnet**:" },
      {
        kind: "code",
        code: `export OC_ACCESS_TOKEN='<创始人给你的 token>'
export OC_COCKPIT='https://<面板域名>'

# 看有哪些手的 bundle
curl -H "Authorization: Bearer $OC_ACCESS_TOKEN" $OC_COCKPIT/bundles

# 看清单(version 是内容哈希,也是缓存失效键)
curl -H "Authorization: Bearer $OC_ACCESS_TOKEN" $OC_COCKPIT/bundles/dev-codex/manifest

# 拉全量并解到手的配置目录
curl -H "Authorization: Bearer $OC_ACCESS_TOKEN" \\
  $OC_COCKPIT/bundles/dev-codex.tar.gz | tar -xzf - -C ~/.codex/`,
      },
      {
        kind: "text",
        text: "下发是**全量**的,不切子集:本地的运行期开关要有米可炊,先给全再在运行期收。",
      },
      {
        kind: "warn",
        text: "**还没做好**:公网侧没有 squad 端点,所以运行期的资源门目前**只在私域生效**。你在公网拿到的就是全量,别以为它已经被收窄过。",
      },
    ],
  },

  {
    id: "project",
    step: "4",
    title: "建一个项目",
    why: "一切皆项目:个人成长、笔记、日常和创业在这里是**平级**的。项目是这套体系的基本单位 —— 记忆按它分区,卡按它归属,派活按它路由。",
    blocks: [
      { kind: "text", text: "声明层是一个文件、一次 PR:" },
      {
        kind: "code",
        code: `# project/core/<slug>.yaml
slug: my-project
title: My Project
category: lab              # 取值见 project/core/labels.yaml
division: engineering      # 必须在 team/core/labels.yaml 里存在
exposure: private          # private | public
description: >
  这一段是**路由面** —— 派活的大脑读它来决定找谁。
  写清楚:做什么、关键决策、当前风险。写虚了就会被派错人。`,
      },
      {
        kind: "text",
        text: "**三层别混**:① 声明层 `project/core/<slug>.yaml`(人写、慢变、进 git)② 运行态在 brain-mcp(机器写、快变:记忆、卡、squad)③ 每只手的物化落点(本地、随时可丢)。往 ① 里塞运行态,是这套体系最常见的走形。",
      },
      {
        kind: "warn",
        text: "`exposure: public` 是**单向门**:内容一旦上了公网,在 git 里改回 private 也召不回来。这一栏想清楚再填。",
      },
      { kind: "text", text: "提 PR 后 CI 会校验 schema 与一致性(比如 `division` 必须真实存在)。" },
    ],
  },

  {
    id: "first-card",
    step: "5",
    title: "领第一张卡",
    why: "这套体系的协作单位是卡,不是聊天记录。走完这一圈,你就算真的接进来了。",
    blocks: [
      {
        kind: "code",
        code: `work_next(role='dev-codex', board='<看板 slug>')
work_context(run_id)          # 卡的全文 + 附件
# ……干活……
work_signal(run_id, sig='done', result=...)`,
      },
      {
        kind: "list",
        items: [
          "干不动就 `sig='blocked'`,**别憋着** —— 卡卡在你手里不动,看板上看不出来,那是最贵的一种失败",
          "怀疑卡已被取消:`work_alive(run_id)`,别把功夫花在一张废卡上",
          "学到了**跨任务仍成立**的结论:`learn_deposit` 回流;只对这一张卡成立的,留在卡里就行",
        ],
      },
    ],
  },

  {
    id: "limits",
    step: "—",
    title: "边界:这些你现在做不了",
    why: "写出来是为了让你**不用去试**。做不到的事被含糊掉,试半天才发现,比直说贵得多。",
    blocks: [
      {
        kind: "list",
        items: [
          "改 `team/core/`(团队治理在创始人手里,走 roster + CI)",
          "生成或吊销准入 token(私域 `dumper/admission.py`)",
          "tailnet 成员管理",
          "在这块公网面板上执行看板动作(放行/解阻)—— 面板只给你 `action_ref` 指路,动作要去私域控制面做",
        ],
      },
      { kind: "text", text: "**还没做好的**(别照着规划文档配):" },
      {
        kind: "list",
        items: [
          "公网侧的 squad 资源门",
          "每只手的 project 物化适配器(声明层已就绪,适配器还没写全)",
          "doctor 的漂移检测",
        ],
      },
    ],
  },
];
