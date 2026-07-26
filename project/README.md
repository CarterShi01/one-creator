# project/ — 项目声明层

**声明在 repo(单向下行)· 运行态在 server(横向同步)· 物化在每只手(可弃)。**

与 [`team/`](../team) 严格对称:`core/` 声明源 → `.gen/` 派生视图 → `materialize/` 编译校验。

设计见 [`docs/design/project-declaration-layer.md`](../docs/design/project-declaration-layer.md),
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

`oc-init` **不写这一层** —— 它只写物化落点(`hermes-home/projects/<slug>/` + `<workdir>/.oc/`)。
所以接入项目零摩擦,暴露的 Windows Server VPS(对 repo 只读)也能接入。新项目会先出现在
物化层,`validate_projects` 报 ⚠「未声明项目」(软门,不阻断干活),补一条 yaml 即可。
