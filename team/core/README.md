# team/core — 第一性内核(你唯一手写的真相源)

打开这个目录 = 团队的**全部第一性定义**。判据只有一条:**只放「元素定义」**——
名词,回答"有哪些能力 / 有哪些角色"。动作、状态、派生、过程一律不进。

> **标准声明协议 + label 体系(重点 hand)+ 物化两性质**的完整设计见 [`docs/design/team-core-protocol.md`](../../docs/design/team-core-protocol.md)。

| 文件 | 索引 / 本体 | 是什么(元素/名词) |
|---|---|---|
| `roster.yaml`(+ `roster.schema.json`) | 索引 | **团队名册**:有哪些角色、各配什么装备 |
| `roles/<role>.md` | 本体 | **角色灵魂**:每个角色的系统提示(roster 指向它)|
| `skills/<name>.md` | 本体 | **自建技能体**:OC 手写的 SKILL.md(`capability/core/catalog.yaml` 指向它;外部 skill 装时拉,不在此)|
| `commands/<name>.md` | 本体 | **控制面命令体**:`/do` `/next` `/learn` `/brain` 的可移植 prompt(`kind:command`,flat-artifact-kinds)|

> **角色索引 + Team-owned 本体在这** = core 是团队角色真相源。全局能力索引已迁到
> `capability/core/catalog.yaml`,Team 通过 roster bindings 消费它。但**不是所有 kind 都有本体**——取决于物化是"内容搬运"还是"指针握手"(见 team-core-protocol §3.4.2):
> - **有本体(内容搬运)**:skill → `skills/`、command → `commands/`(OC 持本体 copy 进手)。
> - **无本体(指针握手)**:**mcp / cc-plugin** 只在 `capability/core/catalog.yaml` 留指针(endpoint / marketplace 引用),内容由手原生机制从源拉,OC 零副本、不进 core。
> - **居中**:**hook** 声明(`kind:hook`)进 `capability/core/catalog.yaml`,CC impl 脚本住 `render/cc/hooks/`(每手实现件,非可移植 → 不进 core)。

## 刻意不在 core 的(及其原因)

| 东西 | 为何出 core | 住哪 |
|---|---|---|
| **manifest**(IR) | **派生**:从 core 编译出来的中间形态,机器算的,不是你写的 | `team/materialize/assemble/manifest.schema.json` |
| **hook impl**(bash 脚本) | **每手实现件**:hook 的 CC 实现(声明本身已进 `capability/core/catalog.yaml` `kind:hook`,是指针;impl 非可移植)| `team/materialize/render/cc/hooks/` |
| **hands**(capability-matrix) | **过程**:同一份装配单怎么物理落地到各只手 | `team/materialize/render/hands.yaml` |
| **squad** | **运行态**:某项目现场实际启用的子集,运行期人手 toggle | `hermes-home/projects/<slug>/`(**不在 repo**) |

> 一句话:**core = 源码;其余 = 编译器 / 适配 / 运行态。** 改 team,先改这里;改完跑
> `team/scripts/install-team.sh` 编译并部署。模型详见 [`docs/design/resource-model.md`](../../docs/design/resource-model.md)。
