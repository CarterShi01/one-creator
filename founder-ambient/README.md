# founder-ambient — 创始人的物理世界，声明式

> **一句话**：notebook 记"我怎么想"，founder-ambient 记"世界是什么"。
> 这里是大脑(Hermes)某个角色在**规划前要查的底数**——人设、人际、系统构建环境、投资、
> 以及自动采集的物理信号——全部 as-code，可被编排大脑感知、消费、据此帮你规划应对。

scheme 的名字叫 **ambient-as-code**（定制 scheme，见 [`SCHEMA.md`](SCHEMA.md)）；
`founder-ambient/` 是它的**第一个实例**（你本人的 ambient）。

设计依据、开源全景、与 notebook/info-interaction-officer 的边界裁决、对外部 AaC 方案的取舍，
见 [`docs/ambient-as-code.md`](docs/ambient-as-code.md)。

## 两类真相 × 一条感知链

ambient 不是一坨数据。它有**两类来源**，再共用**一条感知链**喂给大脑：

```
            ┌─ declared/   你声明的权威真相(人手写) ──────────────┐
真相来源 ──┤                                                      ├─→ situational/  态势 digest
            └─ sources/ → snapshots/ → derived/  机器采的观测快照 ─┘        ↓ context_for_brain
                (声明怎么采)  (原始)    (.amb 本体)                   policies/ 阈值命中
                                                                            ↓
                                                              brain role: ambient-officer(感知+规划)
```

- **declared = "我宣布的设定"**：人设、关系的意义、投资*策略*、系统环境*意图*。人手写、版本化。
  ← 对应 Home Assistant / beancount / Monica。**这是 ambient 的一等公民，不是采集副产物。**
- **observed = "传感器读到的"**：位置、健康、CI 健康、持仓*快照*、最近交互。adapter 采。
  ← 对应 HPI / dogsheep / ActivityWatch。三步:`sources/`(声明怎么采)→`snapshots/`(原始)→`derived/`(归约成 `.amb`)。

冲突时优先级：**observed（事实）> declared（设定）> notebook（观点）**。

## 边界:founder-ambient ↔ notebook

- **notebook = 思想**：主观、叙事、可变的观点，是思考的*产出*。归 `notebook/` 独立 repo。
- **founder-ambient = 物理环境数据化**：客观事实/状态，是思考的*输入*。
- 同一件事两边角色不同：notebook 写"我对这笔投资怎么想"，
  `declared/` 写"我的投资策略设定"，`derived/` 写"当前持仓快照"。

## glue-only:每层骑谁(零自研)

| 层 | 复用的开源/OC 件 | 自研(薄) |
|---|---|---|
| 采集 `sources/` | HPI · dogsheep · beancount · ActivityWatch | 声明式 `*.yaml` 配置 |
| 归约/refresh | **Hermes cron**（`--no-agent --script`，同 learning-loop / workflows） | `scripts/` 薄 runner |
| 态势 digest `situational/` | reflect 范式（同 learning loop Line B） | `situational.schema.yaml` |
| policy 求值 + 规划 | **roster 上的 `ambient-officer` role** + 现成 routing | 声明式阈值(数据) |
| 消费 | MCP resource（`amb://...`，同三客户端 MCP 模式，见 [[im-info-gateway-topology]]） | (L2，defer) |
| 隐私 | notebook/hermes-home 镜像模式 | `.gitignore` + 毕业路径 |

→ **真自研只剩:schemas + sources 声明 + 薄 runner + 一个 role。**

## 隐私边界（重要）

提交进 one-creator（会上 GitHub）的**只有 glue**：scheme / schemas / 模板 / sources 声明 / 文档。
**真实隐私数据绝不进 GitHub 历史**（一去不回，撞 [[core-exposed-security-zoning]] 红线）：

- `declared/*.local.md`、`snapshots/`、`derived/`、`situational/*`(真实)、`policies/*.local.yaml` — **gitignore，本地**

graduation path：数据积累后，按 notebook/hermes-home 先例**毕业成独立私有 repo** `founder-ambient-data` + 容器挂载，glue 留这里。

## 目录

```
founder-ambient/
  ambient.yaml              # 根 manifest:domains 索引 + refresh 声明
  README.md  SCHEMA.md      # 门面 + scheme 总览(索引到 schemas/)
  schemas/*.schema.yaml     # schema-first,按 entity 拆,喂 CI validator
  declared/_templates/*.md  # 人声明真相的模板(提交);真实数据 *.local.md(本地)
  sources/_templates/*.yaml # "怎么采"声明(包开源采集件);真实凭证走 .env
  snapshots/                # 原始快照(gitignore)
  derived/                  # 归约后的 .amb 本体(gitignore)
  situational/              # 态势 digest + context_for_brain(模板提交,真实本地)
  policies/_templates/*.yaml# 声明式阈值(求值骑 Hermes cron,不建引擎)
  scripts/                  # 薄 derive/refresh runner(被 Hermes cron 调)
  docs/ambient-as-code.md   # 设计稿:开源全景 + 架构 + 取舍 + 待决
```

## 状态

🚧 v0 骨架（scheme + 样板 schema）。下一步见 [`docs/ambient-as-code.md`](docs/ambient-as-code.md) §待决/路线。
