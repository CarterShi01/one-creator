> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# BUG-6 深度调研:brain-mcp 连发/并发下的串行阻塞

> 现象(e2e 第二轮发现):连续背靠背调用 brain-mcp 工具(尤其 memory_*/reflux_* 与并发 webui agent 同时)时,
> 后续调用阻塞**数十秒~分钟**;同样的调用**单发/间隔 2-3s 就 0.1s 返回**。

## 1. 实证刻画(本机实测,非推测)

| 实验 | 结果 | 结论 |
|---|---|---|
| 连发 6× `kanban_boards`(只读) | #1=1.5s(冷启)其余 0.1s | **连发本身不阻塞** |
| 连发 5× `memory_read` / `memory_write` | 各 0.1s | memory=**文件 I/O**(非 SQLite),单发不阻塞 |
| 5× `kanban_boards` 并发 | 总墙钟 0.57s | **服务端近乎串行处理**(非 0.1s 真并行)|
| 持 kanban.db 写锁 8s 期间发只读 | kanban_list 0.56s、memory_read 0.15s | **WAL 让读不被写锁挡**(读写不冲突)|
| 持锁期间发写(撞 board db)| 未撞(锁错了 board 的 db)| board=**每板独立 db 文件**,跨板不争锁 |

**关键常量**:`hermes_cli.kanban_db.DEFAULT_BUSY_TIMEOUT_MS = 120_000`(**SQLite busy_timeout = 120 秒**),
WAL 模式 + `BEGIN IMMEDIATE` 写锁。env 可调:`HERMES_KANBAN_BUSY_TIMEOUT_MS`。设计注释明说:
故意调高,"让 SQLite 经 WAL 锁把写者排队,而非在突发时抛 transient `database is locked`"——
**刻意用"挂起"换"不报错"**。且 kanban_db "no retry loops"(基本无 app 层重试)。

**服务模型**:brain-mcp = `FastMCP` + `mcp.run(transport="streamable-http")` = **单 uvicorn 进程 / 单 asyncio event loop**。
31 个工具:24 个 `async def`、7 个 `def`(含 consult/reflux_replay)。

## 2. 根因(两个叠加,互相放大)

### 因素 A — 120 秒 busy_timeout(业界推荐的 24 倍)
WAL 只解决**读↔写**不互斥,**写↔写仍互斥**。一旦两个写者撞同一 board 的 db(webui 的 execute_code +
dispatcher + brain-mcp 的手,都可能写同一板),后到的写者**最多挂 120 秒**等锁,而不是快速失败。
这单条就解释了"数十秒~分钟"的量级。

### 因素 B — 阻塞 I/O 卡在单一 event loop(MCP 服务器的经典坑)
FastMCP 的执行模型(官方 SDK,见 issue #1839/#1646 + gofastmcp 文档):
> **sync 工具**默认派到线程池(不挡 loop);**async 工具永远在 event loop 上跑**。

brain-mcp 的 24 个 `async def` 工具直接调**阻塞**的同步函数(SQLite / 文件 / 经 urllib 打 LKEAP)。
**只要一个 async 处理器卡住**(例如撞上因素 A 的 120s 写锁,或一个慢的 LKEAP HTTP),
它就**堵死整个 event loop → 后面所有请求(哪怕不相干的 memory 文件读)全排队挂起**(head-of-line blocking)。
这正是"明明是文件读、却跟着卡几分钟"的解释。**触发条件 = 并发写者 + 忙的大脑**(=我跑 e2e 第二轮
+ webui agent execute_code 同时压上的那一刻);空载单发时永远碰不到,所以"间隔 2-3s 就好了"。

> 一句话根因:**单 event loop 上的阻塞 I/O + 一个 120s 的锁等待 = 一次写争用就能把整台 MCP 服务器卡住最多两分钟。**

## 3. 业界 & 本架构的共性(可借鉴的思路来源)

- **MCP 服务器并发坑是已知类**:modelcontextprotocol/python-sdk #1839「fastmcp tool func block asyncio」、
  #1646「sync @mcp.tool 不并行」。社区共识:**别在 async 工具里做阻塞 I/O**,要么 `anyio.to_thread`/`asyncio.to_thread`
  下放,要么写成 sync 让 FastMCP 线程池托管。([sources](#sources))
- **SQLite 并发最佳实践**(多篇一致):**WAL + busy_timeout + 短事务,三件套缺一不可**;busy_timeout
  **业界推荐 5 秒(3-5s),≥5s 基本不再报 locked**;>5s 只是把硬错误换成延迟。**120s 远超合理区间**。
  且 WAL 在 **NFS/EFS 网络盘**上不可靠(本架构是本地卷,OK,但若 hermes-home 上网络盘要警惕)。
- **"AI agent 编排用 SQLite" 正是本架构**:多篇 2025-2026 文章的结论惊人贴合 Hermes ——
  > "AI agents 不是高并发系统——大概 5-10 个并发进程、每个每分钟几次写";"每个 agent run 一个独立 SQLite,
  > 就没有写争用、没有多写并发问题、没什么要调"。
  **Hermes 已经在做对的事**:**每个看板一个 db 文件**(per-board 隔离)= 业界推荐的"per-run/per-isolation db"。
  所以 **SQLite 选型没错**(这个规模 SQLite 是对的),问题只在两个**调参/实现**坑(A 的 120s + B 的阻塞 loop)。
- **若并发真长大**:业界标准答案是 **Postgres + `SELECT ... FOR UPDATE SKIP LOCKED`** 做认领队列——
  这和 Hermes dispatcher 的 `claim` 语义**天然同构**(skip-locked = 多 dispatcher 不互相等)。**当前 5-10 手规模用不上。**

## 4. 修复方案(分层,按"风险/收益"排序)

| 层 | 改什么 | 收益 | 风险/代价 | 验证 |
|---|---|---|---|---|
| **T2(主修,推荐)** | brain-mcp **async 工具不再阻塞 loop**:热路径 I/O 用 `asyncio.to_thread(...)` 下放,或改成 sync `def` 让 FastMCP 线程池托管 | 治本:一个卡住的处理器**不再拖垮整台服务器**(消除 head-of-line),并发真并行 | 动 brain-mcp/server.py 多个处理器;本机无 docker 无法运行时验证,需创始人重建后压测 | 复压:持锁制造争用 + 并发发不相干调用,断言不再全卡 |
| **T1(缓解)** | busy_timeout 从 120s 降到**中庸值(10-20s)** via compose env `HERMES_KANBAN_BUSY_TIMEOUT_MS` | 最坏挂起从 2min→~15s | ⚠️ kanban_db 几乎无重试,降太狠会把"挂起"换成"`database is locked` 写丢失"(设计当初故意调高就是怕这个)→ **必须配 app 层重试**才安全 | 同上 |
| **T0(卫生)** | 审 webui `execute_code` / dispatcher 是否持长写事务(长 `BEGIN IMMEDIATE`);保持"一句一事务" | 减少争用源头 | execute_code 是 agent 生成代码,难强控 | 代码审计 |
| **T3(架构,暂不用)** | 看板派发总线迁 Postgres + `FOR UPDATE SKIP LOCKED` | 真多写并发才需要 | 大改;当前规模过度设计 | — |

**推荐**:以 **T2 为主修**(治"整台服务器被一次争用卡住"的本症),**T1 仅作辅助且必须配重试**(否则拿挂起换写丢失,得不偿失)。
T2 保留 120s 超时(写最终仍成功、不丢),只是让"卡住的那一个"不再连累其它请求——这才对准 BUG-6 的真实症状
(不相干调用一起挂)。

### sources
- FastMCP / MCP SDK 并发:[python-sdk #1839](https://github.com/modelcontextprotocol/python-sdk/issues/1839) · [#1646](https://github.com/modelcontextprotocol/python-sdk/issues/1646) · [gofastmcp Tools](https://gofastmcp.com/servers/tools)
- SQLite 锁/busy_timeout:[tenthousandmeters](https://tenthousandmeters.com/blog/sqlite-concurrent-writes-and-database-is-locked-errors/) · [berthub](https://berthub.eu/articles/posts/a-brief-post-on-sqlite3-database-locked-despite-timeout/) · [docsaid](https://docsaid.org/en/blog/sqlite-wal-busy-timeout-for-workers/)
- AI-agent × SQLite 架构:[dev.to: SQLite is best for AI agents](https://dev.to/nathanhamlett/sqlite-is-the-best-database-for-ai-agents-and-youre-overcomplicating-it-1a5g) · [SkyPilot: Abusing SQLite for concurrency](https://blog.skypilot.co/abusing-sqlite-to-handle-concurrency/) · [byteiota: SQLite durable workflows](https://byteiota.com/sqlite-durable-workflows-skip-temporal/)
