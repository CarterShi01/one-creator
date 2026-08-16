# project/ — 项目声明层

> 🧭 架构/现状见 [`docs/design/1-citizens/project-goal-intent.md`](../docs/design/1-citizens/project-goal-intent.md)。**本文只讲怎么用。**
<!-- design-ref: project-goal-intent -->

**声明在 repo(单向下行)· 运行态在 server(横向同步)· 物化在每只手(可弃)。**

与 [`team/`](../team) 严格对称:`core/` 声明源 → `.gen/` 派生视图 → `materialize/` 编译校验。

设计见 [`docs/design/1-citizens/project-goal-intent.md`](../docs/design/1-citizens/project-goal-intent.md),
决策史见 [ADR 0069](../docs/adr/0069-project-declaration-layer-three-tier-separation.md)。

## 这里放什么 / 不放什么

| ✅ 放(慢变声明) | ❌ 不放(快变事实) |
|---|---|
| `slug` `title` `category` | `local_workdir` `substrate`(每手不同 → 物化层) |
| `description`(★路由面) | `git_remote` `remote_host` `note`(私域 → 物化层) |
| `division` `exposure` `board` | `memory` `squad` 卡/消耗(运行态 → brain-mcp) |

## 加一个项目

```bash
# 1. 写声明(文件名必须 == slug)
cp project/core/one-creator.yaml project/core/<slug>.yaml   # 改内容
# 2. 若 team 侧资源要按 project 轴选中它,同步在 team/core/labels.yaml 的 project 轴加一行
# 3. 重生成派生视图 + 过闸
python3 project/materialize/compile/views/gen-projects-view.py
python3 project/materialize/model/validate_projects.py
```

`description` 必填,且**不要留 TODO** —— 它是唯一路由面,空着等于这个项目对派发器不可见。

## ⚠️ exposure 是单向门

`exposure: public` 一旦生效,**已出境的内容收不回来**。`git revert` 只停止后续同步,
不撤销已经到公网的东西。改这个字段前想清楚。

## 与 oc-init 的关系

`oc-init` **不写这一层** —— 它只经 Storage 写 `project.registry`，并在本地写
`<workdir>/.oc/` 可弃缓存。
所以接入项目零摩擦,暴露的 Windows Server VPS(对 repo 只读)也能接入。新项目会先出现在
物化层,`validate_projects` 报 ⚠「未声明项目」(软门,不阻断干活),补一条 yaml 即可。

## 把项目物化到一只手

**物化 = 把项目纳入这只手的管辖范围**。策略不是另立矩阵,而是从
[`team/core/hands.yaml`](../team/core/hands.yaml) 的 `projection` 推导。

```bash
python3 project/materialize/compile/apply.py <slug> --hand claude-code --workdir <项目目录>
python3 project/materialize/compile/apply.py <slug> --hand codex --workdir <项目目录> --rules
```

| 落点 | 会随 git travel? | 何时写 |
|---|---|---|
| `<workdir>/.oc/project.json` | ❌(`.oc/` gitignored,可弃缓存) | 默认总写 |
| `<workdir>/<rules_file>` 托管块 | ✅ | 仅 `--rules`(opt-in) |

- **有 hook 的手**(cc,`ambient.supported: true`)→ `native`:hook 能读 `.oc/project.json`,
  不必污染 repo 内规则文件。
- **无 hook 的手**(codex)→ `degrade`:项目身份只能落进 `rules_file` 才被看见,
  不加 `--rules` 等于白物化(CLI 会警告)。
- **hermes** resident run 的 Project scope 由 Brain 从 Storage `project.registry` 注入；
  不在 Provider Home 保存 Project/Squad/Memory 业务副本。

托管块带 `BEGIN/END` 标记,幂等重写,**不吃块外的人手内容**。

> 想物化到一只新手(如 GitHub Copilot)?先在 `team/core/hands.yaml` 里给它写 descriptor
> —— 而不是先写投影器。未登记的手 CLI 会直接报错。
