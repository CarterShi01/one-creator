# 用户维度 × 账号 × 接入 —— 规格与实施计划

> **状态:** draft-for-review
> **日期:** 2026-08-04
> **形态裁决(创始人 2026-08-04):** 单租户多成员 · 邀请制开户 · 项目可共享但执行严格归个人
>
> **本计划包含:** 给 OC 全部运行期资源加**用户维度**;新建平台级用户表与邀请/登录/踢人流程;
> 把手的接入流程绑定到用户;结构性消除跨用户抢单;把座舱投影从"减法裁剪"改成"加法联邦"。
>
> **本计划明确不包含:** 自助注册、找回密码、计费与配额、跨用户转移所有权、
> 用 profile 表达用户、公网反代私域 WebUI(ADR 0082 不变)。

---

## 0. 决策摘要

1. **用户轴 = `HERMES_HOME` 层级,不是 profile。** profile 已被"角色"占满(30 个);
   而"切 profile"在 Hermes 里本来就是"换一个 `HERMES_HOME`"——家可嵌套,用户是 profile
   的上一层容器。零新机制。
2. **四根正交轴**:在 ADR 0081 的三轴(Role/Profile × Hand/Engine × A2A boundary)之上
   新增 **User/Principal**(归属与隔离)。
3. **归属铁律**:一个资源恰好一个 owner,**所有权永不共享**;共享的只是**可见性**。
4. **抢单靠"不下发"消除,不靠锁。** `work_next` 只返回本人的卡 → 别人的活在你的 API 面上
   **根本不存在**。租约降级为同一用户多台手之间的防重复。
5. **账号是运行期状态,永不进 repo。** 落 `hermes-home/_platform/`,退役 env `OC_PARTNER_USERS`。
6. **身份传播链只有一条,两个入口**:浏览器走 session cookie,手走 Bearer token,
   在可信边界汇成同一个 `principal`,再由它解析出这次调用该读写哪个家。
7. **分两期**:Phase 1 = 归属 + 闸门(逻辑隔离,共享一个家);Phase 2 = 每用户独立家与
   独立 kanban.db(物理隔离)。Phase 1 已足够消除串台,Phase 2 消除的是"看得见"。

---

## 1. 第一性:什么该按用户切,什么不该

判据一句话:**声明期的东西共享,运行期的东西归人。**

| | 声明期(design-time) | 运行期(run-time) |
|---|---|---|
| 谁写 | 人写进 repo | 系统/用户在跑的时候产生 |
| 变化速度 | 慢变、评审、版本化 | 快变、无界增长 |
| 复利方向 | **越共享越值钱**(一个角色定义所有人受益) | **越隔离越正确**(串台即事故) |
| 例 | roster 角色、resources、infra 能力、project 声明、schema/标准 | WorkItem、Card/Run、cron、会话、记忆、凭证 |

这条判据同时解释了你说的"除 team infra 之外":**team infra 恰好就是声明期那一栏**。
它不是被特殊豁免,它是**判据的另一侧**。

> **推论(防漂移)**:声明层**永远单一真相源在 repo**,按用户**物化 N 份**,
> 但**永不按用户分叉声明**。哪天出现"user A 的 architect 角色和 user B 的不一样",
> 就是这条被破了。

---

## 2. 概念模型:四轴正交

ADR 0081 定了三轴。本轮加第四根:

| 轴 | 回答什么 | 载体 | 生命周期 |
|---|---|---|---|
| **User / Principal**(新) | 这活**是谁的**、算谁的、谁能看 | 账号 + `HERMES_HOME` | 运行期,私有,永不进 repo |
| Role / Profile | 干**什么职责** | `profiles/<role>/` | 声明期,共享,repo 版本化 |
| Hand / Engine | 在**哪个席位**执行 | CC / Codex / Hermes | 声明期(hands.yaml)+ 运行期实例 |
| A2A boundary | 是否**独立远端 authority** | agentgateway | 按需 |

**四轴不塌缩的判据**:同一个 user 可以有多个 role;同一个 role 被多个 user 用;
同一个 user 的同一个 role 可以跑在多个 hand 上。任意两轴都不互相蕴含。

### 2.1 物理落点

```
hermes-home/
  _platform/                     ← 平台层(不属于任何用户;gitignored)
    users.json                   ← 用户表:账号 · 状态 · 授权项目 · session_epoch
    invites.json                 ← 邀请码(只存 hash)
    hands.json                   ← 手台账:token hash → (user, hand, engine)
  users/<user>/                  ← 用户家 = HERMES_HOME 的新指向
    config.yaml  SOUL.md  .env
    memories/                    ← MEMORY.md · USER.md(该用户的全局层)
    sessions/
    kanban.db                    ← Phase 2 才真正分开;Phase 1 仍共用上层那份
    cron/
    claude-code/                 ← CLAUDE_CONFIG_DIR:该用户自己的订阅凭证
    projects/<slug>/             ← project.yaml · memory.md · squad.yaml · workitems/
    profiles/<role>/             ← 角色席位:从共享 roster 物化
```

> **为什么 `_platform/` 必须在任何用户家之外**:用户表若落在某个用户家里,那个用户就
> 结构性地能改别人的账号。平台层与用户层是**上下级**,不是平级。

---

## 3. 归属矩阵(逐个资源判定)

**共享(声明层 / team infra) —— 不加用户维度:**

| 资源 | 落点 | 备注 |
|---|---|---|
| 角色 roster | `team/core/roster.yaml` | 物化 N 份,声明一份 |
| 资源 resources / hands | `team/core/*.yaml` | 同上 |
| infra 能力注册表 | `infra/` | ADR 0068 五桶 |
| **项目声明** | `project/core/<slug>.yaml` | 加一个 `members:` 字段(见 §3.1) |
| records/context 标准与 schema | `context/` `docs/adr/*.schema.json` | |
| 底座服务 | brain-mcp · gateway · agentgateway · 服务件 MCP | 一份实例,多用户共用 |

**按用户 —— 必须加维度:**

| 资源 | 今天在哪 | 今天有没有 owner | 要做什么 |
|---|---|---|---|
| **WorkItem** | `hermes-home/projects/<slug>/workitems/*.yaml` | schema 有 `created_by_ref`,**无人据此过滤** | 升为 `owner_ref` 语义并**强制**;list/get 按 user 过滤 |
| **Card / DAG / Run** | `kanban.db` | ❌ 无 | Phase 1 加 owner 归属 + 派发闸;Phase 2 分库 |
| **Cron job** | Hermes `cron.jobs` | ❌ 无(partner 侧直接 `sanitizeCronJobs()` **清空**) | 加 owner;分家后天然分开 |
| **Action 会话** | `sessions/index.json` | ✅ **已有 `owner`** —— 全仓唯一做对的 | 只需把 owner 从 `founder:xxx` 换成真 user id |
| **记忆** | `memories/MEMORY.md` `USER.md` | ❌ | 随家走 |
| **凭证** | `claude-code/` | ❌ | 随家走(🔴 封号红线要求,见 §3.2) |
| **项目物化** | `projects/<slug>/{project,memory,squad}.yaml` | ❌ | 随家走——它本就是"**这只手**对该项目的本地绑定" |
| **work-lease** | `projects/<board>/work-leases.json` | ❌ 注释原文"手侧无稳定 identity" | 加 holder;见 §6.4 |
| **手/机器** | `admission_keys.json` 的 `label` | ❌ 只有 label | `label` 槽位升成 `(user, hand, engine)` |

### 3.1 项目共享怎么表达

你的裁决是"项目可共享,执行严格归个人"。落地为:

- `project/core/<slug>.yaml` 加 `members: [<user-id>...]`(声明层,共享,评审可见)。
- **成员资格 ≠ 资源所有权**:进了 members 只意味着**能看见**这个项目下别人的活,
  以及**能在这个项目下建自己的活**。
- 别人的 WorkItem/Card 对你**只读,且不下发任何动作**——不是把按钮 disable,
  是**不下发**(与 ADR 0082「危险动作因不在闭集里而结构性不可表达」同一条纪律)。

> 今天 partner 的授权项目在 env `OC_PARTNER_USERS[].projects`。那是**从人这边**列项目;
> 改成**从项目这边**列人。理由:项目是评审对象、进 repo、有 exposure 字段;
> 而"谁有权"是项目的属性,不是人的属性。人这边只保留一份派生索引(读时算)。

### 3.2 凭证:两个平面,别混(2026-08-04 更正)

> ⚠️ **本节原先写的是「凭证按用户分开是硬约束,由封号红线推出」。那句已作废** ——
> 它把两个不相干的凭证平面当成了一个。创始人 2026-08-04 指出后更正如下。

| | 谁的凭证 | OC 碰得到吗 | 与本设计的关系 |
|---|---|---|---|
| **手侧** | 每个用户自己机器上的 CC 账号 | ❌ 从不接触 | **无关,不构成任何设计约束** |
| **后台侧** | Hermes 容器的 `CLAUDE_CONFIG_DIR` | ✅ 在 `hermes-home/` 里 | 相关,但不是安全问题 |

**手侧为什么无关**:手接入 OC 只带 admission token;它与 Anthropic 之间怎么认证,
OC 全程不参与、也看不到。每个用户各自的机器、各自的账号。

[`partner-handbook.md`](../partner-handbook.md) 那条 🔴 红线的原始场景是
「让 partner 在**同一台机器**上拥有一个 CC」,风险来自当时的偷懒做法(拷创始人的
`.credentials.json` 给同机另一个 OS 用户)。**那个场景在本设计里不存在** ——
它是一条特定场景的操作纪律,不是普适约束。

**后台侧剩下的真问题,不是封号,是归因与争用**:后台 Hermes 只有一份凭证
(compose 注释写着 "shared with webui")。用户 B 在座舱问一句话 → 中继到后台 Hermes
→ 烧的是那一份额度。

→ 而按 §1 的判据,后台 Hermes 是**底座/team infra**(公司的脑、公司出钱),
**共享是正确的,不是妥协**。所以:

- **不需要**每用户独立的 `claude-code/` 凭证目录;
- **需要**后台 run 的按用户归因(谁烧了多少)—— 那是 §3 归属矩阵的自然延伸,不是新工作;
- 唯一残留的是**速率窗口争用**(几人同时跑会撞 5h 窗口)——**容量问题**,
  加订阅档位或配 API key 兜底即可,不进架构。

---

## 4. 产品顶层:三个流程

设计目标:**创始人不写 YAML、不重启服务、不碰 env,就能开一个人进来并把他的机器接上。**

### 流程 A —— 开户(邀请制)

```
创始人在座舱 [团队 › 成员] → [+ 邀请成员]
  填:显示名 · 授权项目(多选,来自 project 声明层) · 角色档位(成员/只读)
  ↓
系统产出一次性邀请码(7 天有效 · 单次使用 · 只显示一次)
  ↓
创始人带外发给对方(飞书/微信,不进 repo、不进日志)
```

落地:`_platform/users.json` 写一条 `status: invited`,`invites.json` 存 `code` 的 sha256。
**明文邀请码只在产出的那一次返回值里存在**——与 `gate/admission.py:generate()` 同一条纪律。

### 流程 B —— 登录

**首次(激活):**
```
对方打开座舱 → [用邀请码激活] → 输入邀请码 + 设自己的密码
  ↓
系统 provision:建家 hermes-home/users/<user>/ + 物化授权项目的 squad/profiles
  ↓
落 status: active,直接登录进座舱
```

**日常:** 用户名 + 密码 → HttpOnly cookie 会话(复用 [session.ts](cockpit/panel/src/session.ts) 的
HMAC 零状态方案,不建会话表)。

**踢人(新增,多用户下是硬需求):**
今天的会话刻意零状态,代价是"单个会话无法定点吊销"([session.ts:17](cockpit/panel/src/session.ts#L17))。
单人时可接受(改密码即全失效),多人时不行——**踢掉 B 不能要求 A 也重新登录**。

→ 每用户加一个 `session_epoch` 整数,签进 payload;验签后比对。
**踢人 = epoch+1**,该用户所有会话立即失效,别人不受影响。仍然零会话表(只多一个整数)。

### 流程 C —— 接入(把手接上机器)

今天:`curl <brain>/oc | sh` + 一个 admission token,token 的 `label` 靠 env `OC_HAND_MAP`
映射到"手身份"。**没有用户**。

改为:
```
用户在座舱 [我的手] → [+ 添加一台机器]
  填:机器名(如 mac-air) · 引擎(CC / Codex)
  ↓
产出一条完整装机命令(只显示一次),形如:
  curl -fsSL https://<gateway>/oc | OC_TOKEN=<一次性token> sh
  ↓
在那台机器上粘贴执行 → 手接上,且**这只手从此属于这个用户**
  ↓
座舱 [我的手] 列出:机器名 · 引擎 · 最后活跃 · [撤销]
```

**关键:token 就是用户身份的载体。** 手不需要"登录",也不该有第二套账号——
`admission_keys.json` 的条目从 `{label, hash, issued_at, revoked}` 变成
`{label, hash, user, engine, issued_at, revoked, last_seen}`,
`GET /admission` 下发的清单从 `{keys: [hash]}` 变成 `{keys: [{h, u}]}`。

**`oc-init` 与用户的关系:锚里不写用户。**
`.oc/project` 保持只有一行 slug。理由:同一个目录换个人来干活不该要求改锚;
**用户来自 token(机器绑定),项目来自锚(目录绑定)**——两个维度各自解析,不交叉污染。

---

## 5. 身份传播链(整个设计的技术心脏)

```
                                      ┌─ 剥掉客户端带来的同名头 ─┐
浏览器 ──cookie──▶ panel ──Principal──┤                          ├──▶ brain-mcp
                                      │   注入 X-OC-Principal    │      │
手/MCP ──Bearer──▶ gateway ─token→user┘                          ┘      │
                                                                        ▼
                                                        principal context(每次调用)
                                                                        │
                                            ┌───────────────────────────┼──────────────┐
                                            ▼                           ▼              ▼
                                     解析 HERMES_HOME            按 user 过滤      落 owner
                                     (读写哪个家)               (list/next)      (create)
```

### 5.1 唯一的致命面

`X-OC-Principal` 是内部头。**任何一个入口只要漏了"先剥掉客户端带来的同名头",
外部加一行 header 就能冒充任何人。**

铁律,三条,缺一不可:
1. **入口必剥**:panel 与 gateway 在读取请求头的**第一步**就删掉一切 `x-oc-principal*`,
   然后才由自己的鉴权结果注入。
2. **只由可信边界注入**:brain-mcp 只接受来自隧道对端的该头;
   直连 brain-mcp 的调用方(私域内网)按现有 persona 规则处理,不许自带 principal。
3. **回归断言**:照 [gateway/src/smoke.ts](cockpit/gateway/src/smoke.ts) 末尾四条准入断言的
   先例,加一条 **"带伪造 X-OC-Principal 的请求必须被当成匿名"** 的冒烟。
   这一条不过,不许部署。

### 5.2 brain-mcp 侧怎么用

好消息:**"换一个家"的原语已经存在**。
[appliers.py:608-625](brain-mcp/intent/control/appliers.py#L608-L625) 和
[declare_api.py:182](brain-mcp/intent/control/declare_api.py#L182) 已经在做
"临时把 `HERMES_HOME` / `OC_PROJECTS_ROOT` / `OC_MEMORY_ROOT` 换掉再跑"——
今天是为了测试隔离,机制正是我们要的。

→ 把它从"临时工具"提升为**一等的 principal scope**:
```python
with principal_scope(user):     # 设 HERMES_HOME 等一组 env → 该用户的家
    ...                          # 家内的一切 store 自动落到对的地方
```
**代价极小,因为所有 store 本来就从 `HERMES_HOME` 解析**(§0.7 的扫描结论)。

⚠️ 注意:env 是**进程全局**的,并发请求下直接改 env 会串。所以 `principal_scope` 必须是
`contextvars` + 显式传参,**不是**真去改 `os.environ`。今天那两处临时换 env 是单线程脚本
路径,不能照抄进请求路径。这是本轮最容易埋雷的一处。

---

## 6. 逐模块落地

### 6.1 用户表(新)—— 退役 env

今天 [principal.ts:31](cockpit/panel/src/principal.ts#L31) `parsePartnerLogins` 从
env `OC_PARTNER_USERS` 读 JSON:最多 20 个、**密码明文在 env**、改一次要重启公网机、
无状态无法撤销。邀请制要求可撤销/可轮换/有状态 —— env 给不了。

新:`_platform/users.json`
```jsonc
{ "id": "...", "display_name": "...",
  "status": "invited | active | suspended",
  "password_hash": "...",          // scrypt/argon2,不是 sha256
  "session_epoch": 1,
  "created_at": "...", "last_login_at": "..." }
```
授权项目**不存在这里**(存在 project 声明层的 `members:`,见 §3.1),读时算。

> ⚠️ 密码哈希不能沿用 [session.ts:71](cockpit/panel/src/session.ts#L71) 的 `sameSecret`
> (那是 sha256 定长比较,给**校验**用的)。**存储**必须用带成本因子的 KDF。
> 今天单人时密码在 env 里、根本没存储,所以这个问题不存在;有了用户表就存在了。

### 6.2 Panel —— 从"减法"改"加法"

[scopeCockpit](cockpit/panel/src/principal.ts#L211) 今天是减法:
founder 拿全量 → partner 裁掉。多用户下这个方向错了——它假设存在一个"看得见一切"的
基准快照,而那个假设本身就是串台。

改成加法:
```
per-user 投影(自己的家) ── 全量、可操作
        ⊕
共享项目里别人的活 ────── 只读、带 owner 徽标、不下发动作
```
`Principal` 类型从 `founder | partner` 改为 `{ id, role: "owner" | "member", projects: string[] }`。
founder 退化为"role=owner 的普通用户",**不再是一个特殊代码路径**——
今天 [server.ts:293](cockpit/panel/src/server.ts#L293) 那句
`if (principal === null) principal = { kind: "founder", ... }` 的默认兜底必须删除:
多用户下"认不出你是谁就当创始人"是灾难。

### 6.3 Gateway / admission —— token 带上人

- [admission.py](brain-mcp/gate/admission.py):条目加 `user`/`engine`;
  `generate(label)` → `generate(label, user, engine)`;`export_public()` 出 `{h, u}`。
- [shared/admission.ts:97](cockpit/shared/admission.ts#L97) `verify()` → `resolve()`,
  从"返回 bool"变成"返回 `{user, hand} | null`"。**这是本轮改动最集中、也最该配回归的一处。**
- [gateway/src/config.ts:21](cockpit/gateway/src/config.ts#L21) 的 `OC_HAND_MAP` 退役
  ——手身份不再靠公网机的一份 env 映射表,而由私域清单权威给出。
  (顺带修掉一个现存的弱点:今天公网机自己决定 token 叫什么名字。)

### 6.4 抢单:靠"不下发"结构性消除

现状证据:[work_lease.py](brain-mcp/intent/control/work_lease.py) 的头注释记录了
2026-07-14 Mode B 实测——两手并发 `work_next` 各自把同批卡完整重做一遍;
当前只靠 45min **建议性**乐观租约压住,且**租约无持有者身份**(原文:"手侧无稳定 identity")。

三级修复:

| 级 | 做什么 | 效果 |
|---|---|---|
| **① 派发闸(Phase 1,必做)** | `work_next` 只返回 `owner == 本次 principal` 的卡 | 别人的活在你的 API 面上**根本不存在** → 跨用户抢单**结构性不可表达** |
| **② 租约带身份** | lease 记 `holder = (user, hand)` | "是不是我自己没做完的活"不再靠猜(原注释的已知缺陷),降级为**同用户多手**防重复——它本来就该只解这个 |
| **③ 分库(Phase 2)** | 每用户独立 `kanban.db` | 连"看得见别人的卡"都不成立 |

**注意顺序**:① 单独就消除了你担心的串台。②③ 是纵深,不是前提。

### 6.5 Cron

今天真相源是 Hermes 的 `cron.jobs`(单实例单份),partner 侧靠
[principal.ts:259](cockpit/panel/src/principal.ts#L259) `sanitizeCronJobs()` **整个清空**——
那不是隔离,是**藏起来**:job 仍然在跑、仍然消耗额度、仍然可能写到共享落点。

Phase 1:job 加 `owner`,读写两面都过闸(`cron_tools.py` 的 `CRON_INTENTS` 已有闸门骨架,
只需把判据从"是不是 founder 座舱"改成"是不是本人的 job")。
Phase 2:cron 随家走,天然分开。

### 6.6 WorkItem

[workitem.schema.json](workitem/core/workitem.schema.json) 已有 `principalRef` 类型和
`created_by_ref` 必填字段——**地基已经在了,只是没人用它过滤**。

- 语义明确为 **owner**(不只是"谁建的"):`workitem_list` / `workitem_get` 按 principal 过滤;
  `workitem_create` 强制落当前 principal,**不接受调用方指定**。
- [persona.py](brain-mcp/gate/persona.py) 的 `WORKITEM_INTENTS` / `BOT_WORKITEM_INTENTS`
  闸门保持不变,只是在 persona 之外**再叠一层 user 判据**——两层闸正交,不互相替代。
- 转移所有权:**本轮不做**。真要转,走"取消 + 重建",留痕比省事重要。

---

## 7. 分期实施

| 期 | 内容 | 交付判据 |
|---|---|---|
| **W0** | 平台层:`_platform/users.json` + 邀请/激活/登录/踢人;`session_epoch`;退役 `OC_PARTNER_USERS` | 创始人能在座舱开一个账号,对方能激活并登录;踢人不影响别人的会话 |
| **W1** | 身份传播链:admission 加 user;`X-OC-Principal` 注入+**剥离**;brain-mcp `principal` context(contextvars,**不改 env**) | §5.1 三条铁律的冒烟全绿,含"伪造头必须被当匿名" |
| **W2** | 归属落库:WorkItem owner 强制;sessions owner 换真 id;cron 加 owner;回执带 user | 新建的一切资源都有且只有一个 owner |
| **W3** | 派发闸:`work_next` 按 user 过滤;lease 带 holder;`recall_board` 叠 user 判据 | **两个用户的手并发 `work_next`,各自只见自己的卡**(对着 2026-07-14 那个实测场景复跑) |
| **W4** | 接入流程:座舱「我的手」页 + 一次性装机命令 + 撤销 + last_seen | 新成员从零到手接上,全程不碰 env、不重启服务 |
| **W5** | 投影联邦:per-user 投影 + 共享项目合并 + owner 徽标 + 动作按 owner 下发 | 共享项目里看得见对方的活,且**动作按钮根本不在响应里** |
| **W6**(可后置) | 物理隔离:per-user `HERMES_HOME` + 独立 `kanban.db` + 独立执行容器 | Hermes WebUI 侧也不再互相可见 |

**W0–W3 是一个不可分的最小闭环**(账号 → 身份 → 归属 → 闸),中途停下会留下
"有账号但资源没归属"的半成品态,比现状更糟。W4/W5 是产品体验,W6 是纵深。

---

## 8. 不变式(防漂移)

1. **声明层永不按用户分叉**:roster/resources/infra/project 声明单一真相源在 repo,
   按用户**物化** N 份。出现"A 的 architect 和 B 的不一样"= 这条破了。
2. **账号永不进 repo**:`_platform/` 必须在 `.gitignore` 里,且必须在任何用户家之外。
3. **一个资源恰好一个 owner**:所有权永不共享,共享的只是可见性。
4. **`X-OC-Principal` 只由可信边界注入,入口必剥**,且有回归断言守着。
5. **锚不带用户**:`.oc/project` 恒为一行 slug;用户来自 token,项目来自锚。
6. **profile 恒为角色**:任何"给某用户单独建 profile"的冲动,都是本设计被绕开的信号。
7. **认不出身份 = 匿名,不是创始人**:删掉一切"兜底成 founder"的默认。

---

## 9. 诚实的风险与已知缺口

1. **Phase 1 的隔离是闸门级的,不是结构性的。** 共享一个 `kanban.db` 期间,
   直接摸到 Hermes WebUI 的人仍然看得见所有人的卡。可接受的理由:WebUI 按 ADR 0082 是
   **档3 不可控面、本来就不上公网**。但这必须写在部署说明里,**不能让人以为 W3 做完就物理隔离了**。
2. **单库写争用会随用户数变差。** 历史教训在 compose 注释里:曾因缺
   `HERMES_KANBAN_BUSY_TIMEOUT_MS` 而出现 signal 挂满 120s 的"假死锁"。
   多用户会放大这条。这是 W6 的第二个动因(第一个是可见性)。
3. **`principal_scope` 若误用 env 会串号。** §5.2 已点明:
   现存的两处"临时换 `HERMES_HOME`"是单线程脚本路径,**照抄进请求路径就是并发串号**。
   这是本轮最可能出的一个隐蔽 bug,建议 W1 就写一条并发冒烟钉死。
4. **`sanitizeCronJobs()` 式的"清空当隔离"可能还有同类。** W5 前应把
   [principal.ts](cockpit/panel/src/principal.ts) 里所有 `sanitize*` 逐个复核:
   哪些是真裁剪、哪些只是把东西藏起来而资源仍在共享地跑。
5. **CLAUDE.md 的"Hermes 实例永远只有 1 个"需要一句限定。** 那条规则的上下文是**多项目**
   ("不为任何项目重启"),论据是"浪费 + 杀掉跨项目复利"。跨**用户**没有复利可杀,
   且凭证红线要求分开。W6 若落地,应同步把 CLAUDE.md 那段改成
   "**不为任何项目**重启;用户是另一根轴"——而不是让两条规则互相打架。

---

## 10. 需要一并产出的记录

- **ADR**:`00XX-user-dimension-fourth-axis-home-not-profile.md`
  —— 核心决策是"用户轴挂 `HERMES_HOME` 而非 profile",这一条值得单独立档,
  因为它是**反直觉**的(profile 看起来才像身份),且未来一定会被再次提问。
- **design 章节**:新增 `docs/design/identity-and-tenancy.md`,或并入
  [`team-meta-model.md`](../design/team-meta-model.md) 的轴定义段。
- **CLAUDE.md**:§多项目组织 那段的三层(实例/profile/workspace)要补成四层,
  把 user 放在 profile 之上。
- **runbook**:`docs/member-onboarding-runbook.md` 取代
  [`partner-handbook.md`](../partner-handbook.md)(后者的"共享同一批看板/记忆"前提被本轮推翻)。
