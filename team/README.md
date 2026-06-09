# team/ — 我的 agent 天团(team-as-code · monorepo-of-profile-distributions)

把"团队建设"列为系统一级目标:**一处声明 + 版本化 + 一眼看清整个团队的能力集**(profile→skill→tool→workmode + 什么事交给谁),迁移环境一条命令重建。
设计依据见 [`../docs/team-references.md`](../docs/team-references.md)(业界调研:Hermes profile-distribution + A2A AgentCard + squad 布局)。

## 心智模型:team/ = 蓝图,hermes-home = 实例
- **角色元数据真相源 = `roster.yaml`**(tier/division/autonomy/hand/toolsets/skills/does,单一处);`team/profiles/<role>/` 放身份/配置/skill(每个 = 一个**完整 Hermes profile-distribution**)。
- **`hermes-home/profiles/<role>/` = 按蓝图装出来的运行实例**(+ 跑出来的 memories/sessions/creds/state)。
- **方向**:`install-team.sh` 把能力 **单向 git→机器**(SOUL/config/skills 刷进去);**运行态(memories/sessions/creds)永不被覆盖**——靠各 `distribution.yaml` 的原生 `distribution_owned` 清单(只 SOUL/skills 算分发所有、会被更新覆盖,其余保留)。
- 改一个角色能力 = 改 `team/profiles/<role>/` → commit → `install-team.sh` → 生效;`git diff` 就是能力变更记录。

## 目录
```
team/
├── TEAM.md              # ★生成★ 全景视图(一眼看清 role×task×model×skills×tools×hand;勿手编)
├── roster.yaml          # 花名册 manifest(角色 + tier;install 据此装)
├── routing.md           # 什么事→什么角色 + 交接顺序 + 护栏(cto 据此派;借 squad routing.md)
├── HANDS.md             # ★标准★ 执行手:Tool hand vs Agent hand(自带脑的 CC/Codex/未来 X)+ 统一调用契约
├── engines.yaml         # Agent hand 引擎注册表(CC/Codex 的 descriptor;加新 agentic 工具只改这里)
├── plugins.yaml         # 各角色 CC 手的 config(装哪些插件/套件;install 据此写 settings.json)
├── profiles/<role>/     # 每个 = 完整 distribution(= 能力真相源)
│   ├── distribution.yaml      # Hermes 标准元数据(name/version/env_requires)
│   ├── SOUL.md                # 身份(自包含;worker 已内含看板纪律 + 经验沉淀纪律)
│   ├── config.overrides.yaml  # 差异化 delta:model/toolsets/disabled_toolsets/mcp_servers(install 合并,不手写整 config)
│   ├── distribution.yaml      # 原生分发清单(name/version/description/distribution_owned)
│   └── skills/                # 该角色策展 skill(install 时按 roster.yaml 的 skills 裁剪出来)
├── skills/              # 本地策展单文件 skill(如 writing-plans.md;install 按需补进角色)
├── scripts/
│   ├── install-team.sh  # team/ → hermes-home 单向安装(create--clone 拿router配置 + 合并overrides + 裁skills + 挂CC手 + chown)
│   └── gen-team.sh      # 从 roster.yaml 重新生成 TEAM.md
└── reference/              # 外部开源参考项目(只挖不跑):agency-agents(业务 org chart)· voltagent/wshobson(工程)· squad · oh-my-codex · PAI · oh-my-hermes · hermes-paperclip-adapter
```

## 花名册(创业团队:23 agent / 11 division + 3 human)
全景见 **`TEAM.md`**(生成)。按 division:
- **leadership**:cto(只路由总指挥)· chief-of-staff
- **engineering**:architect · dev · frontend · qa · security · code-reviewer · devops
- **product/design/data/domain**:pm · designer · data · **mongolist**(蒙文编码评审)
- **gtm-marketing**:market-researcher · content-writer · seo · social-media · growth · marketing-lead
- **gtm-sales / ops / strategy**:sales · finance · support · researcher
- **👤 human-only(不建 agent)**:founder-ceo · legal · accounting(见 `profiles/_HUMAN.md`)

**tier**:`core`(8,默认装:cto/architect/dev/frontend/qa/security/pm/mongolist)· `optional`(15,`--all` 才装,gtm/ops/strategy)。
**autonomy**(尊重 build-vs-buy):`autonomous`(13,可自跑:工程/研究/编码审)· `hitl-assistant`(10,产草稿、创始人拍板;对外/不可逆动作必须人工门)。
安装:`install-team.sh`(默认 core)/ `install-team.sh --all`(全建)。

## 用法
```bash
# 重建/同步团队到运行时(容器内;-u hermes 免 chown):
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh        # 默认核心4
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh --all  # 含 optional
# 改完 profiles/<role>/ 后重生成全景:
bash team/scripts/gen-team.sh        # → TEAM.md
```

## 迁移新机
`git clone` → `git submodule update --init team/reference/*`(参考项目)→ `install-team.sh` → 能力齐活;
记忆/sessions 从 0 或从 one-creator-notebook 备份恢复。**能力(team/,可复现)与记忆(notebook,累积态)解耦、各自一个 git 仓。**

## 设计取舍(为什么这样)
- **每角色 = 真 distribution**,能力**声明且差异化**(config.overrides + 裁剪 skills),不再 `--clone` 出 N 个一模一样。
- **TEAM.md 生成**(非手写,从 `roster.yaml`)→ 真"一眼看清"且不漂移;**角色元数据单一真相源 = `roster.yaml`**(不再三处重复:原 agent-card.x-oc / distribution 的重复已去)。
- 仍 **glue-only**:Hermes 原生 distribution + A2A 标准 + 两个脚本,不 fork、不锁框架。
- 落地是本仓 `docs/role-capability-and-decision-records.md` §1/§2 的真正实现(能力 = profile-distribution,非手写 catalog)。
