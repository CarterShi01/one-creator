# team/ — 我的 agent 天团(team-as-code · monorepo-of-profile-distributions)

把"团队建设"列为系统一级目标:**一处声明 + 版本化 + 一眼看清整个团队的能力集**(profile→skill→tool→workmode + 什么事交给谁),迁移环境一条命令重建。
设计依据见 [`../docs/team-references.md`](../docs/team-references.md)(业界调研:Hermes profile-distribution + A2A AgentCard + squad 布局)。

## 心智模型:team/ = 蓝图,hermes-home = 实例(ADR 0014/0015)
- **唯一真相源 = `roster.yaml`**(谁存在 + 点菜:tier/division/autonomy/hand/toolsets/disabled_toolsets/skills/mcp/plugins + `description`=路由面)。
- **`roles/<role>.md` = 每个角色的身份(扁平一个 .md = SOUL/人格,唯一不可派生的 per-role 物)。**
- **Hermes 分发样板(config/distribution)不手存,物化时生成**:`gen-profiles.py` 从 `roster + roles/*.md + skills/ + tools.yaml`
  展开成 `.gen/profiles/<role>/`(SOUL+config.overrides+distribution),`install-team.sh` 再单向 git→机器。
- **`hermes-home/profiles/<role>/` = 装出来的运行实例**(+ memories/sessions/creds/state,**永不被覆盖**)。
- 改一个角色 = 改 `roles/<role>.md` 或 `roster.yaml` 一行 → `install-team.sh` → 生效;`git diff` 就是能力变更记录。

## 概念对齐(profile = 业界 Agent · L2)
> 把 profile 钉到业界统一的三层里 —— 这样抄花名册 / 复用能力 / 接编排范式才能即插即用。

业界普遍**三层**,本仓的词各归一层:
- **L3 团队/编排** — crew · team · squad · agent-graph · orchestrator-workers  ← 本仓 **team**(roster 全体 + cto 编排 + kanban)
- **L2 代理/角色** — Agent · role · assistant · subagent · AgentCard          ← 本仓 **profile** ★(对齐点就在这一层)
- **L1 能力/工具** — tool · skill(SKILL.md) · MCP · function                  ← 本仓 **skills / mcp / plugins**

**profile 就是 L2 的「Agent(角色)」**;逐系统它叫:

| 系统 | profile 对应 | 捆什么 |
|---|---|---|
| **Hermes 大脑** | **profile**(字面) | SOUL + skills + mcp + memory + creds = 完整 agent 实例 |
| **Claude Code(手)** | **subagent**(`.claude/agents/<n>.md`) | name + description + tools + model + system prompt |
| **Codex(手)** | agent/profile 配置 + AGENTS.md | 较薄 persona |
| **CrewAI** | **Agent**(`role/goal/backstory` + tools) | ≈1:1(role/goal/backstory=SOUL/description,tools=skills/mcp;Crew=team) |
| **OpenAI Agents / Assistants** | **Agent / Assistant**(instructions + tools) | handoff = 交接 |
| **AutoGen / MS Agent Framework** | **Agent**(system_message + tools) | 编排 = L3 |
| **Letta(MemGPT)** | **agent**(persona block + tools + memory) | persona block ⊂ SOUL |
| **Google ADK** | **Agent**(instruction + tools + `sub_agents`) | sub_agents = L3 |
| **A2A 协议** | **AgentCard** | name + description + `skills[]` + endpoint = profile 的**对外名片标准** |
| **MCP** | ❌ 不是 profile,是 **L1 工具** | profile *用* MCP,≠ MCP |

**两点钉死(最容易混):**
1. **profile ≠ skill/mcp**:skill/mcp 是 L1(装备),profile 是 L2(携带装备的角色)。业界一致:agent 用 tools,agent ≠ tool。
2. **`hand` 是 OC 的第四维(业界几乎没有)**:CrewAI/OpenAI/AutoGen 的 agent 绑死自家 runtime;OC 把"agent 定义"与"哪只手执行它"(`hand`)拆开 → 同一逻辑 agent 物化成 Hermes profile 或 CC subagent。**这是 OC 可移植 / 不锁执行层的独特价值,也是 profile 必须 runtime-agnostic 的原因。** 最贴的可移植标准 = **A2A AgentCard**(本仓已引)。

**复用红利(对齐后即插)**:别人的 agent/subagent 集(agency-agents / wshobson / VoltAgent,见 [`../docs/team-references.md`](../docs/team-references.md))→ 一个 agent = 一个 `roster` role + `roles/<role>.md`;Agent Skills / MCP / plugins → 各 registry;orchestrator-workers / CrewAI process / squad 治理 → team 层。

## 目录(ADR 0016:catalog 壳解散 —— 原生件归原生层、OC 件归 OC 层;文档进 docs/,生成物进 .gen/)
```
team/
├── README.md
├── roster.yaml ★         # 唯一真相源:23 角色 × 元数据 + 能力分配(skills/mcp/plugins/hand/disabled_toolsets)
├── roles/                # 角色身份(每个 = 一个扁平 .md = SOUL/人格)→ 物化成原生 profile 的 SOUL.md
│   ├── dev.md  cto.md …  #   23 个角色 + _HUMAN.md(真人角色声明,不建 agent)
├── skills/               # 〈原生〉自建 SKILL.md(writing-plans / write-adr-from-decision)→ profile skills/
├── tools.yaml        # 〈原生〉MCP/CLI 工具端点注册表 → config.mcp_servers
├── bridge/               # ★〈OC〉external_bridge + 外部执行层(原生没有)
│   ├── engines.yaml      #   执行器(CC/Codex)descriptor 注册表
│   ├── plugins.yaml      #   CC 插件 bundle 来源(per-engine;roster 按 slug 引用)
│   ├── cc/               #   CC 执行器「工作模式」投影(/work · hooks · tool-policy;←原 harness/cc)
│   └── README.md         #   external_bridge = OC 唯一特殊 work
├── team-ops/             # ★〈OC〉团队健康闭环:借 harness 方法论管原生队(底座复用+薄操作面)
│   ├── binding.md        #   ★字典:harness 概念→Hermes 映射+复用/N/A(操作面心脏)
│   ├── STEWARDSHIP.md    #   playbook:加/改/合角色 + 定期体检(你照着走的纪律)
│   ├── checkup.py        #   机械脊柱:一键体检(审计+跑混淆,直接能跑)
│   ├── patterns.md       #   6 模式→spawn/decompose 绑定(定义在 reference/harness)
│   └── routing/          #   路由遥测传感器(score_native[--repeat] · gate · bench · 探针)
├── scripts/              # 物化(声明→运行态)+ 成本闸
│   ├── install-team.sh   #   team → hermes-home 单向安装
│   ├── gen-profiles.py   #   ★从 roster+roles/*.md 生成 .gen/profiles/<role>/ 分发样板(install 先跑它)
│   ├── gen-team.sh       #   roster → .gen/TEAM.md ·  gen-handoff-roles.py ·  project.sh
│   └── cc.sh  cc-headless-guard.sh   # ③ headless 成本闸
├── docs/                 # routing.md(任务→角色+交接)· HANDS.md(加手标准)
├── eval/                 # 测『工作』:执行真值独立核验(validators:dev/qa/security/mongolist)
├── reference/            # 外部 OSS 参考(只挖不跑;git submodule)
└── .gen/                 # ★生成物(勿手编):TEAM.md(提交)· profiles/(gitignored 物化 staging)
```
> **质量两分(测团队 vs 测工作)**:`team-ops/`(含 routing 遥测)= 团队设计对不对(闭环);
> `eval/` = 已交付工作对不对(独立核验)。〈OC〉增量:`bridge/`(外部执行层)+ `team-ops/`(团队健康闭环)。

## 花名册(创业团队)
**全景 + 带标记的组织树见 `.gen/TEAM.md`(★生成,真相源;计数以它为准)。** 按 division:
- **leadership**:cto(只路由总指挥)· chief-consultant(咨询)· chief-of-staff · ruthless-vc(项目级)
- **engineering**:architect · dev · frontend · qa · security · code-reviewer · devops
- **product/design/data/domain**:pm · designer · data · **mongolist**(蒙文编码评审)
- **gtm-marketing**:market-researcher · content-writer · seo · social-media · growth · marketing-lead
- **gtm-sales / ops / strategy**:sales · finance · support · researcher
- **meta(治理 OC 自身)**:oc-revolution(自我进化提案)· agent-ops(团队管理入口)
- **knowledge(项目级 @notebook-manager)**:notebook-gardener · notebook-synthesizer · notebook-editor
- **👤 human-only(不建 agent)**:founder-ceo · legal · accounting(见 `roles/_HUMAN.md`)

**tier**:`core`(默认装:cto/chief-consultant/architect/dev/frontend/qa/security/pm/mongolist/oc-revolution/agent-ops/ruthless-vc)· `optional`(`--all` 才装,gtm/ops/strategy/knowledge 等)。
**autonomy**(尊重 build-vs-buy):`autonomous`(可自跑:工程/研究/编码审)· `hitl-assistant`(产草稿、创始人拍板;对外/不可逆动作必须人工门)。
**project**:`ruthless-vc`@idea-factory · `notebook-*`@notebook-manager(只对该项目部署/可见;缺省=全局)。
安装:`install-team.sh`(默认 core)/ `install-team.sh --all`(全建)。

## 用法
```bash
# 重建/同步团队到运行时(容器内;-u hermes 免 chown):
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh        # 默认核心4
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh --all  # 含 optional
# 改完 roles/<role>.md 或 roster.yaml 后重生成全景:
bash team/scripts/gen-team.sh        # → .gen/TEAM.md
```

## 加一个新角色(ADR 0015:source 端就两处)
扩 super-team 的标准动作 —— **只写"角色身份"+"花名册一行",样板物化时自动生成**:

```bash
# 1) 写人格:roles/<role>.md(就一个文件 = SOUL/身份)。可拷一个相近角色起步:
cp team/roles/dev.md team/roles/data-engineer.md && $EDITOR team/roles/data-engineer.md

# 2) 花名册加一行:team/roster.yaml 的 roles: 下,从 catalog 里"点菜"
#    - name: data-engineer
#      tier: optional            # core=默认装 / optional=--all 才装
#      division: data
#      autonomy: autonomous      # 或 hitl-assistant(产草稿、创始人拍板)
#      hand: claude-code         # 坐哪张椅子(= 默认引擎);none=脑侧编排不下手
#      toolsets: [hermes-cli, terminal, file, code_execution]
#      disabled_toolsets: [...]  # 可选:要关掉的 toolset
#      skills:  [data-science]   # Hermes/marketplace 手艺(名字)
#      mcp:     [playwright]     # 可选:MCP 工具(端点在 tools.yaml)
#      plugins: [wshobson/data-engineering]   # CC 插件(来源在 bridge/plugins.yaml)
#      description: "数据工程:纠错语料/质量评估;【交付物】纠错语料 / 质量评估;【不做】merge / 部署"
#                                              # ★唯一路由面(原生 decompose 只读它);边界用 【交付物】/【不做】 写进文本
#                                              #   (全原生:owns/does_not 已退役,非原生概念)

# 3) 装 + 重生成全景:
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh --all
bash team/scripts/gen-team.sh        # → .gen/TEAM.md 出现新角色
```

**就这些。** `config.overrides`/`distribution`/`skills/` 等 Hermes 分发样板**不用手写** —— `install-team.sh` 会先跑
`gen-profiles.py` 从 roster + `roles/<role>.md` + skills/ + tools.yaml 生成到 `.gen/profiles/<role>/`。

- **要新能力?** 才动各 registry:新 CC 插件 marketplace → `bridge/plugins.yaml` 加一行;新 MCP 端点 → `tools.yaml`;
  自建 skill → `skills/<name>.md`。已有的直接在 roster 里"点名字"即可。
- **加中层/部门?** division 只是标签;**拆解集中在 cto 一个编排脑**,别指望中层角色当活的再拆 agent(见 `docs/research/learning-hermes-execution-model.md` 第十一节)。
- **座位约束**:一个角色的全套 skill 要能装在它 `hand` 那张椅子上;装不下的手艺应分给坐别处的另一个角色(跨执行器 = 跨职业交接 = 卡依赖)。

## 迁移新机
`git clone` → `git submodule update --init team/reference/*`(参考项目)→ `install-team.sh` → 能力齐活;
记忆/sessions 从 0 或从 one-creator-notebook 备份恢复。**能力(team/,可复现)与记忆(notebook,累积态)解耦、各自一个 git 仓。**

## 设计取舍(为什么这样)
- **每角色 = 真 distribution**,能力**声明且差异化**(config.overrides + 裁剪 skills),不再 `--clone` 出 N 个一模一样。
- **TEAM.md 生成**(非手写,从 `roster.yaml`)→ 真"一眼看清"且不漂移;**角色元数据单一真相源 = `roster.yaml`**(不再三处重复:原 agent-card.x-oc / distribution 的重复已去)。
- 仍 **glue-only**:Hermes 原生 distribution + A2A 标准 + 两个脚本,不 fork、不锁框架。
- 落地是本仓 `docs/role-capability-and-decision-records.md` §1/§2 的真正实现(能力 = profile-distribution,非手写 catalog)。
