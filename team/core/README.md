# team/core — 第一性内核(你唯一手写的真相源)

打开这个目录 = 团队的**全部第一性定义**。判据只有一条:**只放「元素定义」**——
名词,回答"有哪些能力 / 有哪些角色"。动作、状态、派生、过程一律不进。

| 文件 | 索引 / 本体 | 是什么(元素/名词) |
|---|---|---|
| `roster.yaml`(+ `roster.schema.json`) | 索引 | **团队名册**:有哪些角色、各配什么装备 |
| `roles/<role>.md` | 本体 | **角色灵魂**:每个角色的系统提示(roster 指向它)|
| `resources.yaml`(+ `resources.schema.json`) | 索引 | **能力清单**:有哪些技能 / 服务 / 工具,定义一次被引用 |
| `skills/<name>.md` | 本体 | **自建技能体**:OC 手写的 SKILL.md(resources 指向它;外部 skill 装时拉,不在此)|

> **索引 + 本体都在这** = core 是团队唯一真相源。注:**MCP 是服务件(指针),不是内容件(本体)**——
> 它只在 `resources.yaml` 留 `kind: mcp` 指针(endpoint),服务器本体跑在底座(`external/mcp/` + docker),不进 core。

## 刻意不在 core 的(及其原因)

| 东西 | 为何出 core | 住哪 |
|---|---|---|
| **manifest**(IR) | **派生**:从 core 编译出来的中间形态,机器算的,不是你写的 | `team/schema/manifest.schema.json` + `team/scripts/` |
| **hooks**(原 `ambient.yaml`) | **动作**:在某时刻自动注入纪律,不是"谁配什么" | `team/bridge/hooks.yaml` |
| **hands**(原 `engines.yaml`) | **过程**:同一份装配单怎么物理落地到各只手 | `team/bridge/hands.yaml` |
| **squad** | **运行态**:某项目现场实际启用的子集,运行期人手 toggle | `hermes-home/projects/<slug>/`(**不在 repo**) |

> 一句话:**core = 源码;其余 = 编译器 / 适配 / 运行态。** 改 team,先改这里;改完跑
> `team/scripts/install-team.sh` 编译并部署。模型详见 [`docs/design/resource-model.md`](../../docs/design/resource-model.md)。
