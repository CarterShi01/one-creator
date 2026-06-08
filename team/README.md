# team/ — 我的 agent 天团(team-as-code · monorepo-of-profile-distributions)

把"团队建设"列为系统一级目标:**一处声明 + 版本化 + 一眼看清整个团队的能力集**(profile→skill→tool→workmode + 什么事交给谁),迁移环境一条命令重建。
设计依据见 [`../docs/team-references.md`](../docs/team-references.md)(业界调研:Hermes profile-distribution + A2A AgentCard + squad 布局)。

## 心智模型:team/ = 蓝图,hermes-home = 实例
- **`team/profiles/<role>/` = 能力的唯一真相源**(git 版本化)。每个子目录是一个**完整 Hermes profile-distribution**。
- **`hermes-home/profiles/<role>/` = 按蓝图装出来的运行实例**(+ 跑出来的 memories/sessions/creds/state)。
- **方向**:`install-team.sh` 把能力 **单向 git→机器**(SOUL/config/skills 刷进去);**运行态永不回流、永不被覆盖**(`team.protected.json` 兜底)。
- 改一个角色能力 = 改 `team/profiles/<role>/` → commit → `install-team.sh` → 生效;`git diff` 就是能力变更记录。

## 目录
```
team/
├── TEAM.md              # ★生成★ 全景视图(一眼看清 role×task×model×skills×tools×hand;勿手编)
├── roster.yaml          # 花名册 manifest(角色 + tier;install 据此装)
├── routing.md           # 什么事→什么角色 + 交接顺序 + 护栏(cto 据此派;借 squad routing.md)
├── profiles/<role>/     # 每个 = 完整 distribution(= 能力真相源)
│   ├── distribution.yaml      # Hermes 标准元数据(name/version/env_requires)
│   ├── SOUL.md                # 身份(自包含;worker 已内含看板纪律 + 经验沉淀纪律)
│   ├── config.overrides.yaml  # 差异化 delta:model/toolsets/disabled_toolsets/mcp_servers(install 合并,不手写整 config)
│   ├── agent-card.json        # A2A AgentCard 标准能力声明(= TEAM.md 的机读源,可移植/可签名)
│   └── skills/                # 该角色策展 skill(install 时按 agent-card 裁剪出来)
├── skills/              # 本地策展单文件 skill(如 writing-plans.md;install 按需补进角色)
├── scripts/
│   ├── install-team.sh  # team/ → hermes-home 单向安装(create--clone 拿router配置 + 合并overrides + 裁skills + 挂CC手 + chown)
│   └── gen-team.sh      # 从 profiles/*/agent-card.json 重新生成 TEAM.md
├── team.protected.json  # 安装永不覆盖的 runtime 路径(memories/sessions/creds/state)
└── source/              # 外部开源参考项目(只挖不跑:squad/oh-my-codex/PAI/hermes-paperclip-adapter)
```

## 花名册(Phase-1 核心 4)
cto(脑·总指挥,只路由)· dev(实现,choose-engine 委派 CC/Codex)· qa(测试)· mongolist(蒙文编码评审)。pm/security/ops 以后 `--all` 扩大。

## 用法
```bash
# 重建/同步团队到运行时(容器内;-u hermes 免 chown):
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh        # 默认核心4
docker compose exec -u hermes hermes-agent bash /one-creator/team/scripts/install-team.sh --all  # 含 optional
# 改完 profiles/<role>/ 后重生成全景:
bash team/scripts/gen-team.sh        # → TEAM.md
```

## 迁移新机
`git clone` → `git submodule update --init team/source/*`(参考项目)→ `install-team.sh` → 能力齐活;
记忆/sessions 从 0 或从 one-creator-notebook 备份恢复。**能力(team/,可复现)与记忆(notebook,累积态)解耦、各自一个 git 仓。**

## 设计取舍(为什么这样)
- **每角色 = 真 distribution**,能力**声明且差异化**(config.overrides + 裁剪 skills),不再 `--clone` 出 N 个一模一样。
- **TEAM.md 生成**(非手写)→ 真"一眼看清"且不漂移;**agent-card.json** 用 A2A 标准 → 能力声明可移植、换 runtime 不丢。
- 仍 **glue-only**:Hermes 原生 distribution + A2A 标准 + 两个脚本,不 fork、不锁框架。
- 落地是本仓 `docs/role-capability-and-decision-records.md` §1/§2 的真正实现(能力 = profile-distribution,非手写 catalog)。
