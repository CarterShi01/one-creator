---
doc: design
title: "Cockpit 语义说明书 — 本地 Runtime Catalog · 动态正文上下文 · 确定性动作"
status: current
summary: "Cockpit Bot 的知识与动作架构：one-creator 构建时导出核心语义，Cockpit 本地检索；Memory/runlog/Artifact 正文按 principal scope 动态读取；LLM 只产闭集候选，UI/业务动作由 Registry+authority 执行并 read-back 验证"
canon: semantic-handbook
adrs: ["0078"]
last_reconciled: "2026-07-29"
---

# Cockpit 语义说明书

## 1. 定位

Semantic Catalog 是 OC 当前真相面向 Cockpit Bot 的**接收者投影**。它回答系统名词、页面目的、可用动作、后台 authority 和成熟度，不持有 Goal/Project/Task/Team/Infra 的业务真相。

Bot 的完整上下文由四路按需编译：

```text
本地 Runtime Catalog   慢变概念/页面/动作/trace
CockpitSnapshot         实时 metadata read-model
动态正文 Context        Memory/runlog/Artifact body
具名 profile            需要计算、正文综合或领域判断时的咨询
```

四路必须在答案 provenance 中分开，不得用一个“AI 回答”标签混淆证据边界。

## 2. 构建与运行拓扑

```text
one-creator current design/contracts/declarations/tests
  -> 精选核心 Semantic Cards
  -> 确定性 export(cockpit-core.v1.json + revision + sha256)
                                      |
oc-cockpit Surface/UI Action Cards ---+
  -> import lock 校验
  -> Runtime Catalog + Founder/Partner 投影
  -> 随 Panel 镜像部署
  -> 本地词法检索 + prompt budget
```

普通解释不穿透核心机。只有以下路径运行时穿透：

| 数据/动作 | 原因 |
|---|---|
| CockpitSnapshot | 快变状态的 authority 在核心机 |
| Memory/runlog/Artifact 正文 | 动态内容必须按 principal/object scope 读取 |
| profile 咨询 | 私域计算、综合和领域判断 |
| 业务写入 | validator、Store 和 receipt authority 在核心机 |

## 3. 卡片模型

公共信封：

```text
schema_version · id · kind · title · summary · domain
aliases[] · tags[] · relations{}
implementation_status · deployment_status
audiences[] · exposure · source_refs[]
inspect_refs[] · operate_refs[] · last_reconciled
```

四种 `kind`：

| kind | 回答 | 专有字段示例 |
|---|---|---|
| `concept` | 它是什么/不是什么 | `meaning`, `not[]` |
| `surface` | 当前工作面看什么 | `route`, `objects[]`, `actions[]` |
| `action` | 能做什么/如何证明 | `effect`, `inputs`, `executor`, `success_predicate` |
| `trace` | 后台怎样穿透 | `entry`, `steps[]`, `authority`, `receipt` |

状态是两根轴：

```text
implementation_status = designed | implemented | verified | deprecated | unknown
deployment_status     = not_deployed | partial | deployed | unknown
```

拿不到部署证据就是 `unknown`，不能从代码存在或已合并推断 `deployed`。

## 4. 所有权

| 内容 | owner |
|---|---|
| 系统概念、五域关系、后台 trace、权限摘要 | `one-creator/docs/handbook/cards/` |
| Cockpit 页面、导航、UI Action | `oc-cockpit/semantic/cards/` |
| 核心导出包 | `one-creator/docs/handbook/.gen/cockpit-core.v1.json` |
| 最终运行目录 | `oc-cockpit/semantic/.gen/*.json` |
| 词法检索、scope、prompt budget | `oc-cockpit/panel/src/semantic/` |
| 页面动作 handler | `oc-cockpit/web/src/actions/` |
| 业务 validator/authority | 现有 Panel + Brain MCP 五域模块 |

一张卡一个文件，按 owner domain 分目录；稳定 ID 由人评审，不由 LLM 自动命名。

## 5. 动态正文上下文

正文不是 Catalog 的一部分，但属于 Bot 可用数据。统一请求使用稳定语义 ref：

```text
memory://<project>
memory://project/<project>
runlog://<project>/<run>
artifact://<task-or-run>/<artifact>
```

运行时规则：

1. Panel 用 HttpOnly session 认证终端 principal，并构造 audience 与允许的 Project refs；浏览器不能自报 scope；
2. `context_read` 只注册在 Founder Cockpit MCP surface，不进入 worker surface；
3. 核心读面只解析稳定 ref，不接受文件路径，并把 Panel 委派范围与进程 scope、Project `exposure=public`
  （Partner）及 Task/Artifact object authority 求交；
4. 核心只返回 `ref/content/content_type/truncated` 与未解析引用数量，不把未解析 URL 原文送出核心机；
5. Panel 为整轮正文设总 byte budget，并以不可信数据定界；
6. 正文不写入 audit、Catalog、BotRun、浏览器 sessionStorage；Partner 无权与不存在统一 not-found；
7. 核心机不可达时只降级正文与实时状态，静态解释仍可用。

当前 MCP principal 是 Brain 进程级身份，不是每次 Panel 登录会话的身份。因此这里是**受信 Panel 委派授权**：
Panel 负责终端用户认证，Brain 负责将委派范围继续收窄，不能把一个 unsigned `audience` 字段描述成核心机
独立认证。若未来威胁模型要求公网 Panel 主机失陷后仍不能扩大读范围，必须新增短期签名 scope ticket 或
per-principal transport；不得继续叠加自报字段。

## 6. 检索

v1 不使用 embedding 或数据库。排序依次考虑：

1. 精确 `id/ref`；
2. 当前 `surface + object`；
3. title/alias/tag/domain 词法匹配；
4. 一跳 relation；
5. audience/exposure/scope；
6. 最多 6 张和固定 byte budget。

召回达不到黄金集门槛时先补 alias/tag；仍不足再评估标准库 SQLite FTS5，不先引入向量服务。

## 7. 动作与 BotRun

动作按执行位置分三层：

| 层 | 执行者 | 例 |
|---|---|---|
| 页面动作 | Web UI Action Registry | navigate/filter/reveal/select |
| 业务草案 | Panel 编译器 | compile change/run |
| 权威写入 | Brain/五域 authority | intent/task/record |

Panel 只返回校验后的 UI `ActionCall`，不能代替浏览器执行页面动作。BotRun 是纯状态机：

```text
transition(run, event) -> run
next_effect(run) -> effect | null
```

副作用由 adapter 执行，结果作为 observation 事件送回。BotRun 只存短期步骤、ref 和 observation；跨时间工作升级为 A2A Task。

## 8. 权限与接收者

Founder 与 Cockpit Partner 从构建阶段生成不同目录。Partner 采用构造式白名单，只含公开概念、授权项目 surface 和只读动作；private Trace 不进入其 artifact。运行时仍由服务端按 principal scope 二次裁剪。

同机 CC partner 与 Cockpit `Principal.kind=partner` 是不同身份，名称不能映射权限。

## 9. 不变量

- Catalog 不持业务真相，每个事实必须指回 source；
- 普通语义检索零网络、零 LLM、零核心机依赖；
- 正文按 ref 动态读取，不静态复制整库；
- LLM 只产候选，不直接执行；
- 不执行任意 selector/URL/JavaScript；
- 写动作继续经过签名草案、目标 validator 与 receipt；
- 成功必须由 view/authority observation 证明；
- 无法验证时返回 unknown/failed，不假成功；
- prompt、正文和凭据不进入审计；
- 新增公共表面未更新 Catalog 时 CI 失败。
