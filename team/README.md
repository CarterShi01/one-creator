# team/ — 我的 agent 天团(team-as-code)

把"团队建设"列为系统一级目标的目录:**声明 + 重建你的角色团队(profile + skill + tool)**,迁移环境时一条命令重建。

## 心智模型:声明(intent) vs 运行时(actual)
- **运行时唯一真相源 = `hermes-home/`**(profiles/skills/memories,gitignored,Hermes 自己的 repo,备份到 notebook)。会随大脑自我编辑而漂移。
- **`team/` = 可复现的声明定义**(进 git):花名册 + SOUL + skill + installer。
- **单向漂移**:`team/build.sh` 把声明 git→机器;机器→git 只手动"上浮"高价值结论(同 CLAUDE.md 记忆纪律)。
- **protect-list**(`team.protected.json`,PAI 式):重建时 memories/sessions/creds/state **永不覆盖**。

## 目录
```
team/
├── build.sh              # 幂等重建器(profile --clone --description + 写 SOUL + 装 skill + 建看板)
├── roster.tsv           # 花名册 manifest(name/tier/description)
├── routing.md           # 显式路由表:任务信号→角色 + 交接顺序 + 护栏(cto 据此派;借 squad routing.md)
├── souls/               # 7 个角色 SOUL(cto/pm/dev/qa/security/mongolist + 可选 ops)
│   └── _worker-discipline.md   # 共享纪律片段(build.sh 追加给每个 worker);含经验沉淀纪律(借 squad history.md)
├── skills/              # 本地策展 skill(monge-ai 专属,如 encoding-review);叠加在 source 之上
├── team.protected.json  # 重建永不覆盖的 runtime 路径
└── source/              # 外部开源内容源(只挖不跑;≠ external 运行、≠ vendor 构建)
    └── oh-my-hermes/    # 当前内容源(MIT);未来:oh-my-codex / hermes-paperclip-adapter / PAI
```

## 花名册(7)
cto(脑·总指挥,只路由)· pm · dev · qa · security · mongolist(默认建)· ops(optional,平台需重写)。
worker 自动追加 `souls/_worker-discipline.md` 的 Hermes 看板纪律。

## 迁移重建(新机)
```bash
git clone <repo> && cd one-creator
git submodule update --init team/source/*   # 若 source 改用 submodule(当前是 vendored 快照)
docker compose exec hermes-agent bash /one-creator/team/build.sh        # 默认 6 角色
docker compose exec hermes-agent bash /one-creator/team/build.sh --all  # 含 ops
```

## 来源 / 设计依据
- 内容源:`source/oh-my-hermes`(Salomondiei08,MIT)。借鉴组织/协议:`Yeachan-Heo/oh-my-codex`(三轴分离角色/技能/工具、marker 管理块、shared-fragment、adapt 引用不吞并)、`danielmiessler/Personal_AI_Infrastructure`(protect-list、backup-before-write、声明 vs runtime)。
- 决策记录:`docs/role-capability-and-decision-records.md` §7。
- installer 演进自 `scripts/setup-role-team.sh`(已退役)。
