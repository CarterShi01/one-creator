# 用户维度 —— 实施计划(逐文件 · 可执行 · 带验收断言)

> ## ✅ 执行完毕(2026-08-04)—— 与计划的九处偏差
>
> W0–W6 全部落地。新增 5 套红绿例(`selftest_users` / `selftest_principal_ctx` /
> `selftest_work_dispatch` / `selftest_ownership` / `selftest_home`)全绿,
> panel smoke 189/189、gateway smoke 43/43,brain 全量套件**零新增失败**
> (8 个既有红与改动前基线逐个相同:缺 `jsonschema`、Windows 临时路径、本地状态依赖)。
>
> 计划与实际的偏差,逐条记在这里 —— **计划正文保持原样不改**,便于对照:
>
> 1. **目录叫 `tenancy/` 不是 `platform/`。** `_paths.py` 把 brain-mcp 全部子目录扁平插进
>    `sys.path` **且插在最前**,一个叫 `platform` 的目录会让读者合理怀疑它劫持 stdlib
>    的 `platform`。同理锁模块叫 `oc_filelock` 而非 `filelock`(PyPI 有同名包,那个是真会劫持)。
> 2. **user id 正则收紧成 `^[a-z][a-z0-9-]{0,30}[a-z0-9]$`**(计划里是 `{1,31}`)。
>    测试抓出 `trail-` 能过 —— 而全仓 slug 约定要求**以字母数字结尾**
>    (`project.schema.json`),否则 `carter-` 与 `carter` 是两个肉眼难分的目录名。
> 3. **`normalize()` 做大小写折叠是刻意的,不是宽容。** id 在创建期已限死小写,
>    故 `Carter` 不可能是真身份;折叠**收窄**身份空间(多对一),同时防住
>    大小写不敏感文件系统上 `Carter/` 与 `carter/` 写进同一个家。
> 4. **账号面切成三档,不是两档。** `USER_ADMIN`(开户/停用/踢人)**不进**公网 panel 面;
>    `USER_AUTH`(登录/激活/踢人判据)进;`HAND_INTENTS`(我的手)也进。
>    判据:前者**造人**(新身份、持久化、打得到私域面),后两者是**已有身份的钥匙与门禁**。
>    → 计划 §4 写的「创始人在座舱开账号」改为**私域面**(:8932 座舱或
>    `python brain-mcp/tenancy/users_store.py invite <id>`),与今天发手 token 的位置一致。
> 5. **`/admission` 双形状下发**(`keys` + `principals`),而非计划里的"新形状 + 回落"。
>    公网机与核心机不会同时发版;双发让**两个方向**的版本差都能跑,代价是几十字节。
> 6. **cron 归属走旁表**(`tenancy/ownership.py`),不给上游 `jobs.json` 加字段。
>    那份数据的真相源是 hermes-agent(webui 平级消费),加字段破 ADR 0033,
>    且上游一次升级就可能把它洗掉 —— 归属静默丢失,表现为"我的定时任务全不见了"。
> 7. **W5 的 scoping 表管的是「分区」,不是「可见性」** —— 这两根轴我一度混了。
>    曾把 `team`/`infra` 对 partner 放行,理由是"创始人说 team infra 共享";
>    但那句话讲的是**不加用户维度**,而 partner 看不到 team 是一条**独立的既有裁决**
>    (smoke 里有断言守着)。已回退,并把这条区分写进 `contract/scoping.ts` 头部。
>    **这是本轮唯一一次差点静默放宽安全边界的地方。**
> 8. **W6 默认关**(`OC_MULTI_HOME=1` 才启用)。W0–W5 已消除串台(逻辑隔离),
>    W6 是纵深;默认开着会让没迁数据的部署"资源全变没"(它们还在旧路径)。
> 9. **顺修了一个既有的红**:`gate/surface.py` 的 `forbidden_bot` 仍在禁 `session_*` 与
>    `agent_run_*`,而 ADR 0088 已把两组显式加进 `PANEL_SURFACE`(并写明不加则整条中继跑不通)。
>    persona.py 改了、断言没跟着改 → 那一条从上一次提交起一直恒红。红的基线会让新测试失去信号。
>
> **实施中发现并修掉的一个真 bug**:`ensure_home()` 预建子目录,导致
> `migrate_home.py` 的「目标已存在 → 跳过」全部命中 —— **一件没搬却报"迁移完成"**。
> 不报错的静默无操作是最坏的一类失败,已从根上去掉这个交叉(ensure 只建根目录,
> 判重改成"存在**且非空**")。
>
> **仍未做、且是有意留下的**:私域 `user_authenticate` 侧没有独立限流
> (今天只有 panel 的 `createLoginThrottle`;一个被攻陷的 panel 可以绕过自己的闸)。
> 已写进 `users_api.py` 的 docstring。
>
> ---

> **状态:** ready-for-execution
> **日期:** 2026-08-04
> **配套规格:** [`user-dimension-account-and-onboarding-spec-and-plan.md`](user-dimension-account-and-onboarding-spec-and-plan.md)
> **本文是什么:** 规格文档回答"为什么这么设计",本文回答"改哪个文件的哪一行、怎么验证它对了"。
> 每一步都有**可机检的验收断言**;断言不过 = 这步没做完,不许进下一步。

---

## 0. 调研新增的五条硬发现(它们改变了计划)

规格文档写完后我把每个要改的文件都读了。五条新事实,其中 **2 条是真实漏洞**:

### 🔴 发现 1:`session_*` 的 `owner` 是调用方传参,私域**不校验**

[`sessions_api.py:28,37,45,53,61`](../../brain-mcp/intent/cockpit/sessions_api.py#L28) 五个工具全是
`async def session_xxx(owner: str, ...)`,直接把 `owner` 透传给
[`session_tools.py`](../../brain-mcp/native/sessions/session_tools.py) 做过滤。
panel 在 [`server.ts:117`](../../cockpit/panel/src/server.ts#L117) 用 `sessionOwner(principal)` 填它。

**私域从不验证"调用方真的是这个 owner"。** 今天安全只因为 `is_orchestrator()` 闸 + 只有一个
founder。一旦有第二个用户能走到这套工具,**传一个别人的 owner 字符串就能读/删他的会话**。

→ **修法:`owner` 参数整个删掉**,从请求 principal 取。参数留着就是留着一个后门。

### 🔴 发现 2:快照缓存的键里没有用户

[`cockpit_routes.py`](../../brain-mcp/serve/cockpit_routes.py#L96) 的 `_CACHE["key"] == board` ——
缓存**只按 board 分键**。多用户下 A 先请求、B 60 秒内再请求,B 拿到的是 **A 的快照**。

→ 缓存键必须变成 `(principal, board)`。这条属于"不改就直接串台",优先级等同发现 1。

### 🟢 发现 3:要的头注入模式**已经存在**,不用发明

[`proxy.ts:26`](../../cockpit/gateway/src/proxy.ts#L26):
```ts
const STRIP = new Set(["authorization", "cookie", "x-oc-face", "x-oc-hand", "x-oc-public-base"]);
```
注释原文:「**这三个头是网关的断言,不允许请求方伪造**」——先剥后注,正是规格 §5.1 要的纪律。
`x-oc-principal` 加进这个集合即可,**不新建机制**。

panel 侧 [`tunnel.ts:45`](../../cockpit/panel/src/tunnel.ts#L45) 的 `headers()` 是**从零构造**
`Headers` 对象,天然无透传风险,只需增发一个头。

### 🟢 发现 4:ASGI 中间件是现成的接入点

[`audit.py:67 middleware(app)`](../../brain-mcp/gate/audit.py#L67) 已经在
**逐请求读全部 header**(`scope["headers"]`),今天只用来记审计。
把 principal 解析 + 写 contextvar 挂在这里 = **一处覆盖 `/mcp` 与 `/cockpit/*` 全部路由**,
不必碰任何一个工具实现。

### 🟡 发现 5:`principal` 概念已存在,但是**进程级**的

- [`surface.py:31 surface_for(principal, role)`](../../brain-mcp/gate/surface.py#L31) 已按 principal 决定能力面;
- 但 principal 来自 env `OC_MCP_PRINCIPAL`,在**注册期**读;
- [`server.py` 头注释](../../brain-mcp/server.py)明写:
  「完整 role-in-URL(单进程按连接 `/p/<principal>/role/<role>` 发不同面)**待 FastMCP 多挂载,本步未做**」。
- [`workitem_api.py:26`](../../brain-mcp/intent/control/workitem_api.py#L26)
  `register(mcp, *, io, principal, role, ...)` 同样是注册期拿 principal,
  用 `_principal_ref(principal)` 盖 `created_by_ref`。

**这是本计划最重要的一条约束**,直接推出 §1 的架构裁决。

---

## 1. 贯穿全局的架构裁决:**能力面 vs 数据面分离**

FastMCP 的工具注册是**进程级**的(`@mcp.tool()` 在 `register()` 里跑一次)。
要让"不同用户看到不同工具"必须多挂载,而上游还不支持——server.py 自己写了"本步未做"。

**如果把用户维度绑在"能力面"上,本计划立刻卡死在一个上游阻塞点上。**

裁决:**把两件事切开。**

| | 能力面(哪些工具存在) | 数据面(工具碰哪些数据) |
|---|---|---|
| 粒度 | **进程级**,按 `(principal-class, role)` | **逐请求**,按 user |
| 机制 | `surface_for()` 条件注册(**一行不改**) | contextvar + 每个 store 按 user 解析 |
| 谁决定 | 部署拓扑(:8930 手面 / :8932 座舱 / :8933 panel) | 请求头 `X-OC-Principal` |
| 本轮动它吗 | ❌ 不动 | ✅ 全部工作在这里 |

**推论:多用户下的隔离不靠"看不见这个工具",靠"这个工具查不到别人的数据"。**
这与 ADR 0082「危险动作因不在闭集里而结构性不可表达」并不矛盾——那条讲的是**动作种类**
(能力面,仍按 role 收窄),这里讲的是**数据归属**(数据面,按 user 收窄)。两根轴,两道闸,正交。

> 好处:整个计划**零上游依赖**,不等 FastMCP 任何特性。

---

## 2. W0 —— 平台层:用户表与账号流程

**目标:** 创始人能在座舱开账号、发邀请码、踢人;对方能激活并登录。退役 env `OC_PARTNER_USERS`。

### 新增文件

| 文件 | 职责 |
|---|---|
| `brain-mcp/platform/users_store.py` | 用户表 CRUD + 邀请码。**纯 stdlib**,原子写 + flock(照抄 [`workitem_store.py:39 _file_lock`](../../brain-mcp/native/workitem/workitem_store.py#L39),它已含 `msvcrt`/`fcntl` 双分支) |
| `brain-mcp/platform/password.py` | `scrypt` 派生 + 定长比对(`hashlib.scrypt`,stdlib) |
| `brain-mcp/intent/cockpit/users_api.py` | MCP 工具 `user_invite` / `user_list` / `user_activate` / `user_suspend` / `user_revoke_sessions` |
| `brain-mcp/tests/selftest_users.py` | 见验收断言 |

### 改动文件

| 文件 | 改什么 |
|---|---|
| [`_paths.py`](../../brain-mcp/_paths.py) | 子目录列表加 `"platform"` |
| [`persona.py`](../../brain-mcp/gate/persona.py) | 新增 `USER_ADMIN = frozenset({...})`;并入 `COCKPIT_ONLY`;**绝不进 `PANEL_SURFACE`**(理由同 `cron_create`:给 LLM 开账号面 = 注入面自复制) |
| [`server.py`](../../brain-mcp/server.py) | `import users_api` + 条件注册 |
| [`gate/surface.py`](../../brain-mcp/gate/surface.py) | `cockpit_principals()` 的真相源从 env 改为 users_store(env 保留为 bootstrap 回退) |

### 数据形状 `hermes-home/_platform/users.json`

```jsonc
{ "schema_version": 1,
  "users": [{
    "id": "tseme",                    // ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$
    "display_name": "…",
    "role": "owner | member",         // owner = 原 founder
    "status": "invited | active | suspended",
    "password": {"algo":"scrypt","salt":"…","hash":"…","n":16384,"r":8,"p":1},
    "session_epoch": 1,               // 踢人 = +1
    "created_at": "…", "last_login_at": null
  }],
  "invites": [{
    "user_id": "tseme", "code_hash": "sha256…",
    "expires_at": "…", "used_at": null
  }] }
```

**授权项目不在这里**——在 project 声明层的 `members:`(W2)。这里存了就是第二份真相。

### 验收断言(`selftest_users.py`)

1. 表里**不含任何明文**:邀请码与密码 `json.dumps(store)` 里搜不到
2. `activate` 用错码/过期码/已用过的码 → 三者返回**同一个** `invalid_invite`(不给 oracle)
3. `activate` 成功后该邀请码立即不可复用
4. `verify_password` 对 10 万次错密码耗时不随"前几位对不对"变化(定长比对)
5. `suspend` 后 `authenticate` 立即失败
6. `revoke_sessions` 使 `session_epoch` +1
7. 并发 `activate` 同一码(线程 ×8)**恰好 1 次成功**(flock 生效)
8. `_platform/` 路径**不在**任何 `users/<user>/` 之下(路径断言,防未来重构挪错)

---

## 3. W1 —— 身份传播链(最高风险步,单独成期)

**目标:** 浏览器与手两个入口的身份,汇成 brain-mcp 里一个逐请求可读的 principal。

### 3.1 私域侧:contextvar + ASGI 中间件

**新增** `brain-mcp/gate/principal_ctx.py`:
```python
import contextvars
_CURRENT = contextvars.ContextVar("oc_principal", default=None)

def set_current(p): return _CURRENT.set(p)      # 返回 token 供 reset
def current():                                   # fail-closed
    p = _CURRENT.get()
    if p is None: raise PrincipalMissing(...)
    return p
def current_or(default): return _CURRENT.get() or default
```

> ⚠️ **必须是 contextvars,绝不能改 `os.environ`。**
> [`appliers.py:608-625`](../../brain-mcp/intent/control/appliers.py#L608) 和
> [`declare_api.py:182`](../../brain-mcp/intent/control/declare_api.py#L182) 现有的
> "临时换 `HERMES_HOME` 再换回来"是**单线程脚本路径**;搬进请求路径就是并发串号。
> 这是本计划最可能出的隐蔽 bug。
>
> ✅ contextvar 能穿过 [`server.py` 的 `_io`](../../brain-mcp/server.py):
> `asyncio.to_thread` 内部做 `contextvars.copy_context()`,值会跟进工作线程。
> **但这一条必须写一条并发冒烟钉死,不能靠"我记得是这样"。**

**改** [`audit.py`](../../brain-mcp/gate/audit.py):
- 加 `PRINCIPAL_HEADER = "x-oc-principal"`
- `middleware()` 里解析该头 → `principal_ctx.set_current(...)` → `await app(...)` → `reset(token)`
- 审计行加 `"principal"` 字段(今天只有 `hand`)
- **形状闸**:不匹配 `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` 一律当**匿名**,不当报错

**改** 各 store 的根解析(Phase 1 只加归属,**不换家**):
`session_tools.py` / `workitem_store.py` / `cron_tools.py` 的 `_root()` / `default_root()`
暂不动;W6 才让它们按 principal 解析家。

### 3.2 公网侧:两个入口都注入

**改** [`gateway/src/proxy.ts`](../../cockpit/gateway/src/proxy.ts):
```ts
// :26 —— 加一个键
const STRIP = new Set([..., "x-oc-principal"]);
// :28 —— 从"返回名字"改成"返回身份对"
export function identityOf(token, cfg): { user: string; hand: string }
// :42 —— 多注入一个头
h.set("x-oc-principal", identity.user);
```
**改** [`shared/admission.ts`](../../cockpit/shared/admission.ts):
- `verify()` 保留(布尔语义别的地方在用),**新增** `resolve(token, opts): Promise<{user, hand} | null>`
- 清单缓存的形状从 `Set<string>` 改为 `Map<hash, {u, h}>`
- ⚠️ **向后兼容**:`/admission` 若返回旧形状 `{keys: ["<hex>"]}`,`resolve` 回落
  `{user: "", hand: "hand-xxxx"}` 并**记一条告警**——公网机与私域机不同时发版是常态,
  不兼容就是一次全员 401。

**改** [`brain-mcp/gate/admission.py`](../../brain-mcp/gate/admission.py):
- 条目加 `user` / `engine` / `last_seen`
- `generate(label, user, engine)`;`export_public()` 出 `{"keys": [{"h":…, "u":…}]}`
- **迁移**:读到旧条目(无 `user`)时视作 owner 的手,并在 `list` 输出里标 `⚠ legacy`

**改** [`panel/src/tunnel.ts`](../../cockpit/panel/src/tunnel.ts):
- `TunnelOptions` 加可选 `principal?: string`
- `headers()` 增发 `x-oc-principal`
- `callTool` / `fetchSnapshot` 签名多带 principal(**显式传参**,不用模块级可变状态——
  panel 是并发服务器,模块级状态就是串号)

**改** [`panel/src/server.ts`](../../cockpit/panel/src/server.ts):
- 🔴 **删掉 :293** `if (principal === null) principal = { kind: "founder", ... }`
  ——"认不出你是谁就当创始人"在多用户下是灾难
- 机器 token 走到这里时,principal 来自 `resolve(token)` 的结果,而非兜底

### 验收断言

| # | 断言 | 落在哪 |
|---|---|---|
| 1 | 带伪造 `X-OC-Principal: victim` 的请求 → 被当**匿名**,绝不冒充 | `gateway/src/smoke.ts`(照抄末尾四条准入断言的形制) |
| 2 | 同上,panel 入口 | `panel/src/smoke.ts` |
| 3 | 100 并发不同 principal 的调用,各自读到**自己的** principal | `selftest_principal_ctx.py`(**本计划最重要的一条测试**) |
| 4 | contextvar 穿过 `asyncio.to_thread` 不丢 | 同上 |
| 5 | `resolve()` 遇旧形状清单不 401,且记告警 | `panel/src/smoke.ts` |
| 6 | 未带 principal 的调用 → `PrincipalMissing`,**不静默当 owner** | `selftest_principal_ctx.py` |

---

## 4. W2 —— 归属落库

**目标:** 每个新建资源都有且只有一个 owner;存量数据一次性回填。

### 4.1 会话(🔴 修发现 1)

**改** [`sessions_api.py`](../../brain-mcp/intent/cockpit/sessions_api.py):五个工具的
`owner: str` 参数**全删**,改 `owner = principal_ctx.current()`。
**改** [`panel/src/server.ts:412,424,442,451,464`](../../cockpit/panel/src/server.ts#L412):
不再传 `owner`;`sessionOwner()` 函数删除。
**改** [`session_tools.py`](../../brain-mcp/native/sessions/session_tools.py):函数签名不变
(它已经是对的),只是 owner 值域从 `"founder:xxx"` 变成裸 user id。

> 断言:`sessions_api` 的任何工具签名里**不得再出现 `owner` 参数**(静态断言,
> 照抄 [`selftest_projection_board.py`](../../brain-mcp/tests/selftest_projection_board.py)
> 那种"文件里出现某字符串即红"的形制)。

### 4.2 WorkItem

**改** [`workitem_api.py`](../../brain-mcp/intent/control/workitem_api.py):
- `_principal_ref()` 的入参从 register 期的 `principal` 改为 `principal_ctx.current()`
- `workitem_list` 加 owner 过滤;`workitem_get` 非本人 → **`not_found`**(不是 403,不给存在性 oracle)
- 保留 register 期 principal 作**回退**(私域本地 stdio 调用没有请求头)

**改** [`workitem.schema.json`](../../workitem/core/workitem.schema.json):
`created_by_ref` 语义升为 owner。**不改字段名**——改名要迁移全部存量 YAML,
收益只是措辞。在 `description` 里写清楚它现在同时是归属键。

### 4.3 Cron

**改** [`cron_tools.py`](../../brain-mcp/native/cron/cron_tools.py) + `cron_api.py`:
job 加 `oc_owner` 字段(**加前缀**——真相源是 Hermes 的 `jobs.json`,
它是上游的数据结构,加裸 `owner` 有撞名风险)。
读面按 owner 过滤,写面校验 owner。

**改** [`projection/adapters/cron.py`](../../brain-mcp/projection/adapters/cron.py):
`jobs()` 加 owner 参数。
**删** [`principal.ts:259`](../../cockpit/panel/src/principal.ts#L259) 的 `sanitizeCronJobs()`
恒空逻辑——它是"藏起来"不是隔离(job 仍在跑、仍烧额度)。

### 4.4 存量回填

**新增** `brain-mcp/platform/backfill_owner.py`(一次性,幂等,`--dry-run` 默认):
- 全部 WorkItem YAML:缺 `created_by_ref` → 填 owner
- `sessions/index.json`:`owner: "founder:x"` → `"x"`
- cron `jobs.json`:缺 `oc_owner` → 填 owner
- **先备份再改**,并打印逐条 diff

> 验收:`--dry-run` 跑两次输出一致;真跑一次后再跑 `--dry-run` 输出**为空**(幂等)。

---

## 5. W3 —— 派发闸(消除抢单)

**目标:** 两个用户的手并发 `work_next`,各自只见自己的卡。

### 改动

**改** [`work_api.py:work_next`](../../brain-mcp/intent/control/work_api.py):
在 `K.awaiting_hand()` 之后、`LEASE.split_and_acquire()` 之前,插一道
**按 owner 过滤**——过滤在派发前,不在展示前。

卡的 owner 从哪来(Phase 1,单库):
1. 卡 → root Card → WorkItem 的 `created_by_ref`(主路径)
2. 兜底:卡所属 board → project → `members`,单成员则归他
3. 都判不出 → **不派给任何人**,并在响应里给一条 `unattributed` 提示

> **fail-closed 是刻意的。** 现有 `LEASE` 的注释写着"fail-safe:任何异常 → 全部当 fresh
> (宁可重复劳动,不可漏派)"——那个取舍在**单用户**下对。多用户下反过来:
> 宁可漏派(有人喊一声),不可**派错人**(串台且无人察觉)。
> 这是一次**有意的取舍反转**,要在代码注释里写明,否则后人会"修"回去。

**改** [`work_lease.py`](../../brain-mcp/intent/control/work_lease.py):
- 租约值加 `holder: {user, hand}`
- `split_and_acquire(board, cards, holder)`;同 holder 的租约**不算 leased**
  ——直接解掉原注释里那条已知缺陷("同一只手断线重连后自己的卡也会显示 leased")
- ⚠️ 该文件用裸 `fcntl`(Windows 上 import 就炸)。既然要改,顺手换成
  `workitem_store.py` 那个 `msvcrt`/`fcntl` 双分支的锁,让本机也能跑测试

**改** `recall_api.py` 的 `recall_board`:persona 判据之外叠 user 判据。

### 验收断言(`selftest_work_dispatch.py`)

1. 两 principal 并发 `work_next` 同一 board → 交集为空
2. A 的卡在 B 的响应里**根本不出现**(不是 `leased`,是不存在)
3. 判不出 owner 的卡 → 谁都拿不到,且响应里有 `unattributed`
4. 同一 user 的两只手 → 第二只看到 `leased`(原语义保留)
5. 同一 user **同一只手** 重连 → 自己的卡**不**显示 leased(修掉的旧缺陷)

---

## 6. W4 —— 接入流程(座舱「我的手」)

**目标:** 新成员从零到手接上,全程不碰 env、不重启服务。

| 改动 | 位置 |
|---|---|
| MCP 工具 `hand_issue` / `hand_list` / `hand_revoke` | 新增 `brain-mcp/intent/cockpit/hands_api.py` |
| 一次性装机命令拼装(明文 token **只在返回值出现一次**) | `hands_api.py`,照抄 `admission.generate()` 的纪律 |
| 面板路由 `GET/POST/DELETE /api/hands` | [`panel/src/server.ts`](../../cockpit/panel/src/server.ts) |
| 前端「我的手」页 | `cockpit/web/src/` |
| `last_seen` 回写 | [`audit.py`](../../brain-mcp/gate/audit.py) 中间件里顺手更新 |

**不改** [`bundle_routes.py`](../../brain-mcp/serve/bundle_routes.py) 的 `/oc` 脚本逻辑——
token 由用户粘贴时带入,脚本本身与用户无关(保持它是纯声明投影)。

**不改** `.oc/project` 锚格式(规格 §4 的裁决:锚不带用户)。

### 验收断言

1. 明文 token 只在 `hand_issue` 返回值出现;`hand_list` / 落盘文件里都搜不到
2. `hand_revoke` 后该 token 最坏 60s 失效(`shared/admission.ts` 的 `CACHE_MS`)
3. 用户 A 看不到用户 B 的手列表
4. 撤销别人的手 → `not_found`

---

## 7. W5 —— 投影联邦(从减法改加法)

**目标:** 共享项目里看得见对方的活;动作按钮**根本不在响应里**。

| 改动 | 位置 | 说明 |
|---|---|---|
| 🔴 缓存键加 principal(**修发现 2**) | [`cockpit_routes.py`](../../brain-mcp/serve/cockpit_routes.py#L96) | `_CACHE["key"] == (principal, board)` |
| `build()` 加 principal 参数 | [`snapshot.py:91`](../../brain-mcp/projection/snapshot.py#L91) | 逐 adapter 下传 |
| adapters 按 owner 过滤 | `adapters/{workitems,cron,kanban,records}.py` | |
| `Principal` 类型重定义 | [`principal.ts:14`](../../cockpit/panel/src/principal.ts#L14) | `{id, role: "owner"\|"member", projects[]}`;`founder`/`partner` 二分退役 |
| `scopeCockpit` 减法 → 加法 | [`principal.ts:211`](../../cockpit/panel/src/principal.ts#L211) | 自己的全量 ⊕ 共享项目里别人的只读 |
| WorkItem/Card 加 `owner` 字段 + 徽标 | `cockpit/contract/*.ts` + `cockpit/web/src/` | |
| 动作**按 owner 下发** | [`actions/registry.ts`](../../cockpit/panel/src/actions/registry.ts) | 非本人 → 动作数组为空,不是 disabled |

**改** [`project.schema.json`](../../project/core/project.schema.json):加 `members` 数组。
⚠️ 该 schema 是 `additionalProperties: false`,**不加 schema 就写不进去**;
同时要改 `project/project-ops/validate_projects.py`(校验 id 在 users 表里)。

### 验收断言（Panel tests + `web/ui-contract/`）

1. member 看得见共享项目里 owner 的 WorkItem,且该条目的 `actions` 为**空数组**
2. member 看不见非共享项目的任何东西(含存在性)
3. 两个 principal 连续请求快照 → **各自拿到自己的**(缓存键回归,直接钉发现 2)
4. `scopeCockpit` 对 member 不返回 `areas`/`goals`/`infra`/`intents`(现有约束保持)

---

## 8. W6 —— 物理隔离(可后置)

**目标:** 每用户独立 `HERMES_HOME` 与独立 `kanban.db`。

| 步骤 | 内容 |
|---|---|
| 8.1 | store 根解析改为 `principal_ctx` 驱动:`session_tools._root()` / `workitem_store.default_root()` / `cron_tools` / `memory_tools` / `records_tools` / `projects_registry` / `audit.log_path()` —— **共 7 处**,全部已在 `HERMES_HOME` 下,改的是"从哪取 home" |
| 8.2 | 迁移脚本:`hermes-home/*` → `hermes-home/users/<owner>/*`(保留兼容软链一个版本周期) |
| 8.3 | compose:每用户一个 `hermes-agent` 执行容器,`HERMES_HOME` 与 `CLAUDE_CONFIG_DIR` 各自挂载 |
| 8.4 | 投影层跨家联邦读(W5 的加法在这里从"一个库里过滤"变成"读 N 个家") |
| 8.5 | 同步改 [`CLAUDE.md`](../../CLAUDE.md) 的三层段落 → 四层,并给"Hermes 实例永远只有 1 个"加上"**不为任何项目**重启;用户是另一根轴"的限定 |

> ⚠️ **原先这里写着「凭证红线例外:每用户独立的 `claude-code/` 必须提前到 W0」。该条已撤回**
> (创始人 2026-08-04 指正)。理由见规格文档 §3.2:
> · **手侧凭证与本设计无关** —— 每个用户各自的机器、各自的 CC 账号,OC 从不接触;
> · **后台 Hermes 凭证共享是正确的** —— 它是底座/team infra,公司的脑、公司出钱,
>   与"除 team infra 外按用户切"一致;
> · 真正需要的是**后台 run 的按用户归因**(W2 的自然延伸),不是拆凭证;
> · 残留的**速率窗口争用**是容量问题(加订阅档位 / API key 兜底),不进架构。
>
> → **W6 不含凭证拆分,且没有任何一格需要提前。**

---

## 9. 依赖顺序

```
W0 用户表 ─┬─▶ W1 传播链 ─┬─▶ W2 归属 ──▶ W3 派发闸 ──▶ ✅ 串台消除
           │              │
           │              └─▶ W4 接入流程(依赖 W1 的 admission 改造)
           │
           └─────────────────▶ W5 投影联邦(依赖 W2 的 owner 字段)
                                      │
                                      └─▶ W6 物理隔离(可后置)
```

**W0→W1→W2→W3 是不可分的最小闭环。** 中途停会留下"有账号但资源没归属"的半成品态
——比现状更糟(现状至少诚实地只有一个用户)。W4/W5 是产品体验,W6 是纵深。

---

## 10. 回归测试总表

| 测试 | 位置 | 守什么 |
|---|---|---|
| `selftest_users.py` | 新增 | 明文不落盘 · 邀请码不可复用 · 并发激活恰好一次 |
| `selftest_principal_ctx.py` | 新增 | **并发不串号** · 穿 `to_thread` · 缺 principal fail-closed |
| `selftest_work_dispatch.py` | 新增 | 跨用户派发交集为空 · 无主卡不派 |
| `selftest_sessions.py` | 改 | 工具签名里**不得再有 `owner` 参数**(静态) |
| `selftest_workitem_api.py` | 改 | list 按 owner 过滤 · 他人 get 回 `not_found` |
| `selftest_cron.py` | 改 | job owner 过滤 |
| `gateway/src/smoke.ts` | 改 | **伪造 principal 头 = 匿名** |
| `panel/src/smoke.ts` | 改 | 同上 · 旧清单形状兼容 · 快照缓存按 principal 分键 |
| `web/ui-contract/members-permissions.spec.ts` | 迁移期 UI contract | member 看得见但点不动 |

全部纳入 [`brain-mcp/run-selftests.sh`](../../brain-mcp/run-selftests.sh)。
⚠️ 新测试若不 import `hermes_cli`,记得加进该脚本的 `VENDOR_FREE` 数组,否则裸 CI 上跑不到。

---

## 11. 每期的回滚方式

| 期 | 回滚 |
|---|---|
| W0 | 用户表是新文件;`OC_PARTNER_USERS` 回退路径保留一个版本周期 |
| W1 | principal 头缺失时回落 register 期 principal(= 今天的行为)→ 摘掉头即回滚 |
| W2 | owner 字段是**增量**,老代码忽略它照跑;回填脚本先备份 |
| W3 | 一个 env 开关 `OC_DISPATCH_BY_OWNER=0` 退回今天的全量派发 |
| W4 | admission 旧形状仍被 `resolve()` 接受 |
| W5 | `scopeCockpit` 新旧两条路径并存一个版本周期,按 `Principal.role` 分流 |
| W6 | 迁移保留兼容软链;compose 可切回单容器 |

---

## 12. 已拍板的两件事(2026-08-04)

### 12.1 user id = 不可变小写 slug

```text
^[a-z][a-z0-9-]{1,31}$        # 例:carter · tseme
```

| 决定 | 内容 |
|---|---|
| id | **不可变**。登录用户名就用它,不另设 handle(这个规模下两层 id 是过度设计) |
| `display_name` | **可改**,UI 显示的是它 —— 改名压力 99% 被它吸收 |
| 保留字 | `_platform` `admin` `system` `oc` `hermes` `founder` `anonymous` `public` |

**保留 `_platform` 是硬要求**:W6 之后 `hermes-home/users/<id>/` 与 `hermes-home/_platform/`
是兄弟目录,撞名即灾难。校验落在 `users_store.create()`,并配一条 selftest。

**为什么不用邮箱**:它会进 `created_by_ref`、目录名、审计行;而邮箱会变(换公司/换域名),
这三处都是改一次要迁移全量存量的地方。且把 PII 烙进 git 相邻产物没有必要。

**为什么不用 UUID**:审计行与 `principal://` ref 会变得不可读。那是**每天**的成本,
而改名是**一次性**的成本 —— 用日常成本换一次性成本,方向错了。

> ⚠️ **不能直接复用现有的 `PRINCIPAL_ID`。**
> [`principal.ts:29`](../../cockpit/panel/src/principal.ts#L29) 是
> `/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/`,允许**大写**与**点**,两个都是目录名的坑:
> · 大写 —— Windows/macOS 大小写不敏感,`Carter` 与 `carter` 是同一个目录;
> · 点 —— 让 `.` 与 `..` 成为合法 id。
> 新 id 的正则必须**比它更窄**。W0 里两处正则并存(登录名校验沿用旧的向后兼容,
> 新建用户走新的),W5 统一。

### 12.2 W6 后置,且**没有任何一格需要提前**

原本以为凭证拆分是封号线、必须提前 —— 该判断已撤回,见 §8 的更正框与规格 §3.2。
W6 整体后置到 W0–W5 闭环跑通之后。
