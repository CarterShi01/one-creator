# 资源使用统计：框架侧的通用方案（Contexture Usage Ledger）

> 日期：2026-11-25。状态：**已实施**（Contexture `202b414`，OC 本分支）；与设计的出入见第七节。
> 起因：资源页首屏的「热度」排序（[规格](../work/wi_20261125-resource-experience-unification/context/spec.md) 第 5 节）。
> 所有者的判断：资源都经 HTTP 和 MCP 被读写，热度本质上是「最后一次修改、近几天用了几次」这类统计，
> 是框架的通用能力，OC 的热度只是它的一个应用。

## 一、结论：想法合理，有一处前提要修正

**合理的部分。** 「这个对象最近被谁读过、改过、用了几次」是任何建在 Contexture 上的业务都会要的事实：
OC 用它排首屏，以后也可以用它找出没人用的团队能力、长期没人碰的项目资料、某个 Agent 最常用的动作。
它和业务无关，只和「一次调用碰到了哪些对象」有关，放在框架里只写一次，各业务按自己的方式解读。

框架里其实已经有它的雏形：`contexture/core/model/telemetry.py` 的 `Telemetry`。每次 Tool 调用后
`ExecutionAPI` 会记一笔，按**节点**（Tool 或 Role 的 ref）累计调用次数、失败次数和最近一次时间。缺的三样正好是这次要的：

1. 它按**节点**计，不知道调用碰到的是**哪个业务对象**（`project://site` 还是 `project://docs`）；
2. 它只在**内存**里，重启就没了，也没有按天的窗口；
3. 它只看得见 **MCP 这一扇门**。

**要修正的前提。** 「所有资源都经 contexture-mcp」只对 Agent 成立。OC 有两类入口：

| 入口 | 谁在用 | 经过 Contexture 吗 |
|---|---|---|
| MCP（`contexture_invoke` / `contexture_invoke_read_only`） | Agent | 经过：都汇到 `ExecutionAPI.invoke` |
| 人用的 HTTP（`oc_app/http_api`，如 `/v1/projects`、`/v1/project-resources/read`） | 客户端、网页、手机 | **不经过**：`routes.py` 写明「Capability 和 HTTP 是同一组 Module API 之上的两个平级入口」，HTTP 直接调模块门面 |

Contexture 自己的 `contexture.web.Route` 是指向 Tool 的 HTTP 地址，走它的请求会经过 `ExecutionAPI`；
但 OC 选了平级入口，所以人在页面上的读写框架看不见。如果只在框架的执行点上记，**人的使用会整个缺失**，
排序就只剩 Agent 的使用。

所以框架要提供两样：在自己的执行点上**自动**记；同时给不经过它的平级入口一个**同一套词汇的记录接口**。
OC 在自己唯一的 HTTP 分派处接上这个接口，两扇门的使用落进同一本账。

## 二、框架侧：Usage Ledger

### 2.1 记什么：一条使用

```python
@dataclass(frozen=True, slots=True)
class Use:
    subjects: tuple[str, ...]   # 碰到的业务对象，如 ("project://site",)；空则只记节点
    action: Literal["read", "write"]
    door: str                   # "mcp" | "rest" | 业务自报的入口名，如 "app"
    node: str                   # Tool ref 或入口自己的操作名
    principal: str              # 谁：principal id
    actor: Literal["human", "agent", "system"]
    at: datetime                # UTC
    failed: bool = False
```

- **对象用 URI 表示**（`<kind>://<id>`），框架只把它当不透明字符串，按前缀查询；不同业务各起各的 kind。
- **读还是写**：MCP 由门决定（只读门就是 read），平级入口由业务声明（GET 是 read）。
- **谁**：principal 来自现有的 `principal_of`；`actor` 由 principal 的种类推出（OC 里 Agent 的 OAuth 客户端是 agent，
  账号会话是 human，后台任务是 system）。

### 2.2 怎么知道碰到了哪个对象：Tool 自己声明

```python
Tool(name="read-resource", ..., subjects=Subjects.from_arguments("project", template="project://{project}"))
Tool(name="create-task",   ..., subjects=Subjects.from_result("ref"))          # 新建的对象在结果里
Tool(name="move-task",     ..., subjects=Subjects(lambda arguments, result: (...)))  # 少数复杂情况
```

- 声明是 Tool 的可选字段，不声明就只记节点（与现在的 `Telemetry` 相同）。
- 框架在调用**之后**求值：既拿得到参数，也拿得到结果；求值出错只丢掉这一笔，**从不改变调用结果**（沿用 `report()` 的原则）。
- 平级入口用同一个 `Subjects` 声明：OC 的 `ApiRoute` 加一个 `subjects=` 字段，同一种写法。

### 2.3 不经过框架的入口怎么记：一个记录函数

```python
from contexture import usage
usage.record(subjects=("project://site",), action="read", door="rest", node="GET /v1/projects/read",
             principal=principal)          # 在当前绑定的账本上记一笔
```

框架不关心它从哪来，只保证词汇、去重和存储与 MCP 那边完全一样。

### 2.4 去重：一次「使用」不是一次请求

页面会轮询、预取、30 秒刷新一次状态；如果每个请求都算一次，排名量的是轮询频率而不是人的使用。框架在写入前合并：

| 情况 | 规则 |
|---|---|
| 同一 principal、同一对象、同一动作，**10 分钟内**再次发生 | 只更新最近时间，不加次数 |
| 请求带 `X-Contexture-Intent: background`（客户端的后台刷新、预取） | 不记 |
| 调用失败 | 记 `failed`，不计入使用次数 |

窗口长度是账本的参数，默认 10 分钟。客户端只给后台请求加这个头，用户点出来的读取不加。

### 2.5 存什么：按天汇总，不留流水

账本不保存每一次调用，只保存汇总（量小、不含调用内容）：

```
usage_daily (subject, actor, action, day)          -> count, failed
usage_last  (subject, actor, action)               -> last_at, last_principal
usage_seen  (subject, principal, action)           -> last_at      -- 去重用，按 10 分钟窗口
```

- 保留 90 天（参数），过期的按天删除。
- 框架自带两种实现：`InMemoryUsageLedger`（默认，测试用）和 `SqliteUsageLedger(path)`（只用标准库 `sqlite3`）。
  业务可以换成自己的存储，只要实现 `UsageLedger` 协议。
- 写入放在调用返回之后的后台小批量里（每秒或每 50 笔落一次盘），不拖慢调用；进程退出时刷盘。

### 2.6 怎么查：窗口 + 衰减分

```python
ledger.query(prefix="project://", windows=(1, 3, 7, 30), actor=None, principal=None) -> list[SubjectUsage]

SubjectUsage(
    subject="project://site",
    last_read_at=..., last_write_at=..., last_actor=...,
    counts={"1d": {"read": 3, "write": 1}, "3d": {...}, "7d": {...}, "30d": {...}},
    score=4.6,     # Σ 当天次数 × 0.5^(距今天数 / 半衰期)，半衰期默认 3 天，写入的权重是读的 2 倍
)
```

- 窗口和半衰期是查询参数，不是存储结构；同一本账可以给不同业务出不同的分。
- 分数只用来排序，**业务界面不显示分数**（规格 3.2）。

### 2.7 与现有 Telemetry 的关系

- `Telemetry.record(ref)` 保留，语义不变（节点级、内存）。
- `ExecutionAPI` 在同一个位置再调一次账本：`report_use(ledger, Use(...))`，同样不影响调用结果。
- `ContextureOptions` / `ContextureApplication` 增加 `usage_ledger=` 参数；不给就是 `InMemoryUsageLedger`。

### 2.8 边界

- **数据不出实例。** 账本只在这台 OC 里；没有上报、没有官方汇总（与「官方不碰用户数据」一致）。
- 只记「谁、什么时候、碰了哪个对象、读还是写」，**不记参数和内容**。
- 账本可以整个关掉（`usage_ledger=None` 即不记），关掉后排序退回规格 5.1 的已有事实。
- 将来多人共用一台 OC 时，查询可以按 principal 看自己的使用，也可以看全体；默认看全体。

## 三、OC 侧：只是它的一个应用

1. **声明对象**：OC 的 Tool 与 `ApiRoute` 加 `subjects=`。对象 URI 沿用现有的：
   `project://<slug>`、`work://task/<id>`、`team://role/<name>`、`agent://<agent_key>`。
   先覆盖四个资源页用到的读写：项目与项目资料、任务与租约、团队成员与草案、Agent 会话与自述。
2. **接上平级入口**：在 `oc_app/http_api` 唯一的分派处调用 `usage.record`，带上 `ApiRoute` 的声明和当前 principal。
   `SpaceHttpApplication` 这类自带分派的入口同样在一处接上。
3. **客户端标出后台请求**：工作区的 30 秒状态刷新、首开后的右栏补读、预取加 `X-Contexture-Intent: background`。
4. **一个读接口**：`GET /v1/usage?prefix=project://`（人用）。Agent 暂时不需要。
5. **排序**：规格 5.1 的第二层从「最近活动时间」改为「衰减分，分数相同再按最近时间」；第一层（等你处理的在前）不变。
   卡片说明改成真实的使用：「今天打开过 · 本周 5 次 · 昨天有更新」。
6. 之前写的 `resource-ranking.ts` 保留结构（两层、冻结、原因文字），只把输入换成账本的查询结果；
   拿不到账本（旧服务端、关掉了）时退回现在的做法。

## 四、要推翻或改的已有东西

| 已有 | 改成 |
|---|---|
| 规格 5.2「以后再考虑的热度」、16「不采集使用数据」 | 改为：使用统计由框架账本提供，数据不出实例，可以关掉 |
| ADR 0174 第 5 条「只用已有事实，不采集使用数据」 | 新增一条框架 ADR（Contexture 仓库），OC 的 ADR 0174 改一句并引用它 |
| `query/views/resource-ranking.ts` 的输入 | 增加账本查询结果；结构不变 |
| 团队「最近改动」取自右栏改动记录 | 取自账本的 `last_write_at` |

## 五、实施顺序与工作量

| 步 | 内容 | 在哪 | 大约 |
|---|---|---|---|
| 1 | `Use`、`Subjects`、`UsageLedger` 协议、内存与 SQLite 两种实现、去重、查询、单元测试 | Contexture | 半天 |
| 2 | `ExecutionAPI` 接入、`usage.record`、`ContextureOptions.usage_ledger`、框架 ADR 与文档 | Contexture | 2 小时 |
| 3 | Contexture 发一个版本，OC 的锁文件升级 | 两边 | 1 小时 |
| 4 | OC：Tool / `ApiRoute` 声明对象，HTTP 分派接 `record`，`/v1/usage`，后台请求打标 | OC 后端 | 半天 |
| 5 | OC：排序改用账本，卡片说明，测试与界面合同 | OC 前端 | 2–3 小时 |

## 六、请所有者确认的三点

1. **10 分钟合并窗口、90 天保留、3 天半衰期**这组默认值是否可以（都能改，影响的只是排序手感）。
2. **人和 Agent 的使用是否合在一起算热度**。建议合在一起，但写入的权重高于读取；卡片说明分开写（「你今天打开过 · Agent 本周用了 4 次」）。
3. 这次是否**先只做 OC 需要的四类对象**，其他 Tool 的对象声明以后按需补。

## 七、实施记录（2026-11-25）

所有者同意按本方案推进；第六节三点按建议值落地（10 分钟 / 90 天 / 3 天半衰期；人和 Agent 合计热度、写入权重 2；只覆盖四类对象）。

**Contexture**（`contexture-mcp` master `202b414`，框架 ADR 026）

- `contexture.usage`：`Subjects`（`template` / `result` / 自定义函数）、`Use`、`SubjectUsage`、`UsageLedger` 协议、`InMemoryUsageLedger`、`LedgerTelemetry`（包住原有 Telemetry，`record_use` 给应用自己的入口用）。
- `contexture.server.SqliteUsageLedger`：标准库 sqlite3，WAL，批量写入；两张表 `usage_daily`、`usage_last`。
- 对象声明是 Tool 的**类属性** `subjects`，不进披露内容，不改图摘要。
- `ApplicationRuntime` 与托管运行时（`ExecutionAdapterRegistration.subjects`、`ManagedRuntime(usage=)`）在调用后记录；记录失败从不影响调用结果。

**与设计的出入**

| 设计 | 实施 | 原因 |
|---|---|---|
| `ContextureOptions.usage_ledger`、`usage.record` 模块函数 | 记录器作为 Telemetry 传入；应用入口用 `LedgerTelemetry.record_use` | 少一个全局，和现有 Telemetry 一处接入 |
| 按 principal 分开的每日汇总 | 只按 actor（human / agent / system）分开 | OC 是单人实例；按人的维度以后需要时加列 |
| 客户端给 30 秒刷新、预取打 `X-Contexture-Intent: background` | HTTP 读取一律不记；只有写入和页面上报的「打开」进账本。上报接口仍认这个头 | 列表读取不是对每一项的使用，不记读就不需要给每个后台请求打标 |
| `SpaceHttpApplication` 等自带分派的入口也接上 | 只接了 `HUMAN_ROUTES` 的统一分派 | 四个资源页的写入都在这里；Space 文件夹导入/导出以后按需补 |

**OC**

- 存储布局：`storage/core/layout.yaml` 新增 `oc.usage-ledger`（`state/usage.sqlite`，cache / ephemeral，不备份——丢了只是排序重新开始），`oc-owned-resources.json` 登记数据集 `usage.ledger`；路径由主机启动时从存储目录解析后传入（`configure_usage_ledger`），不读环境变量。
- `oc_app/platform/usage.py`：进程内唯一账本（存储根下 `state/usage.sqlite`；没有存储根时用内存；`OC_USAGE_LEDGER=off` 关闭）；`oc_actor`：`oauth_mcp`、`hand` 凭据是 Agent，`app_session` 与账号会话是人。
- Tool 声明：项目资料读写、项目、任务（11 个 Tool + 认领）、团队成员与草案。托管运行时的注册带上 `subjects`。
- `oc_app/http_api/routes.py` 的 `ROUTE_SUBJECTS`：项目资料写入、项目暂停/继续/归档、任务写入、草案；`routing.py` 在成功响应后记录。
- `oc_app/http_api/usage.py`：`GET /v1/usage`（只接受四个前缀）、`POST /v1/usage/views`（每次最多 8 个对象）。
- 前端：`query/usage.api.ts`、`surfaces/resource/report-view.ts`；项目、团队卡片墙读账本；四个详情页上报打开；`resource-ranking.ts` 第二层先比衰减分，卡片说明加「今天打开过 · 本周 N 次」。
