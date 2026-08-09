---
doc: design
title: "hermes-home/ — 大脑运行时之家:内容分类 · authority 联邦 · 备份边界"
status: current
summary: "hermes-home 是大脑的原生 home,也是唯一自带 git 的一级目录;OC 借它的形状不改它的机制,内容各归各的 authority;家可嵌套——实例/用户/profile/workspace 四层各管一件事,平台表住在所有用户家之外;记忆自 ADR 0098 起分两处:上游原生 memories/(curated,不碰)与 OC 的中心 memory/ 空间(tier1+tier3),运行日志一层仍未建;备份是白名单制,oc.db 与看板库不在其中(前者靠导出、后者是已知取舍)"
canon: brain-home
adrs: ["0098", "0097", "0004", "0021", "0039", "0041", "0055", "0056", "0058", "0072"]
last_reconciled: "2026-08-08"
---

# hermes-home/ — 大脑运行时之家

> **本章讲这个桶装什么、每类内容的 authority 在哪、什么进备份什么不进。**
> 每项目资产的三层职责 → [`per-project-home.md`](per-project-home.md)。
> 学习回流管道 → [`learning-loop.md`](learning-loop.md)。profile 与分发 → [`resource-model.md`](resource-model.md)。

## 1. 它是什么

`hermes-home/` 是**大脑的原生 home**,按形态轴属于"运行时"这个桶。它有两条别处没有的性质:

1. **它自己是一个 git 仓库**,自动提交并推送到备份远端;对主仓而言它是 ignored 的。
2. **它的机制不是我们写的** —— 配置、身份、记忆、技能、插件、定时任务,全是上游的原生布局。
   **OC 借它的形状,不改它的机制。**

所以本章的重点不是实现,而是**边界**:谁往里写、什么进备份、哪些结论能从这里被引用。

## 2. 内容分类与 authority

| 内容 | 是什么 | authority | 进备份 |
|---|---|---|---|
| `config.yaml` | 模型路由 · 审批模式 · 手的工作目录 | 上游原生 | ✅ |
| `SOUL.md` | 大脑身份与路由 | 上游原生 | ✅ |
| `memories/` | 全局 curated 记忆(`MEMORY.md` / `USER.md`)+ reflux 队列 | 上游原生(ADR 0021 红线) | ✅ |
| **`memory/`** | **中心 Memory 空间**(ADR 0098):tier1 单期 Context + tier3 项目长期正文 | OC(`domains/memory/`) | ✅ |
| **`oc.db`** | 运行期结构化真相(workitem/record/lease/session) | OC(`kernel/oc_store.py`) | ❌ **DB 永不进 git**;写时导出的文本进 |
| `projects/<slug>/` | 每项目之家(身份 / squad / 用量状态 / WorkItem 导出) | OC(按 slug) | ✅ |
| `skills/` · `plugins/` | 技能与插件 | 上游原生 + OC 物化 | ✅ |
| `cron/` | 原生定时任务 | 上游原生 | ✅ |
| `_platform/` | 账号表(`users.json`)与归属旁表(`ownership.json`)—— **平台级,在所有用户家之外** | OC(`brain-mcp/domains/identity/`) | 表本身 ✅ / 初始密码 ❌ |
| `users/<id>/` | 多用户开启时每人的家(profile 与 `oc.db` 住在里面) | 见 §5 | ✅ |
| `.env` · 看板库 · 缓存 | 密钥 / 运行态 | 见 §4 | ❌ |

> ⚠️ **`memory/` 与 `users/` 的分区方向相反,别照抄。** `oc.db` 按家走
> (多家开了就是 `users/<id>/oc.db`);中心 Memory **一个部署一个空间**,永远是
> `<HERMES_HOME>/memory`,按 project 切、不按 user 切(`memory_space.root()` 刻意不经
> `home_for(principal)`)。判据见 [`memory-plane.md`](memory-plane.md) §2。
>
> **已迁走**:`projects/<slug>/memory.md`、`projects/<slug>/{docs,notes,resources}/`、
> 顶层 `resources/` 三处正文已随 storage-convergence M1 并进 `memory/`。读到旧路径别按"还在那"推理。

`_platform/` 是 `users/` 的**兄弟而不是子孙**:平台表若住进某个用户家,那个用户就结构性地
能改别人的账号。这条被断言钉死,见 [`tenancy.md`](tenancy.md)。

**联邦引用,不吞并**:大脑记忆只放跨项目的高层事实与**指针**;
项目级的关键决策留在**该项目自己的仓库**里(随代码走),大脑指过去而不复制过来。

> 知识中枢(notebook)**已从这里迁出**,现在是独立仓库。它不在大脑的家里。

跨项目共享资料这一格仍然存在,只是**落点从顶层 `resources/` 换成了 `<HERMES_HOME>/memory/_global/`**:
它不是 team 能力注册表,也不是个人 notebook,装的是跨项目可复用但还不一定可执行的资料 ——
工具/API 使用、外部文档摘录、会议讨论、操作手册。等它稳定成"agent 怎么做一类事",
再经 `/learn` 提炼成 team skill。

## 3. 记忆分层

大脑记忆是**有界、精选的快照** —— 每轮注入系统提示且有长度上限,所以它是索引,不是仓库。

| 层 | 落点 | 状态 |
|---|---|---|
| **全局 / 共享** | `memories/{MEMORY.md, USER.md}` —— 用户画像、跨项目约定、**指针** | ✅ 已建(留在上游原生面) |
| **每项目** | `memory/<project>/*.md`(tier3),由回流管道写入 | ✅ 已建 · **M1 起在中心空间** |
| **单期 Context** | `memory/<project>/<wi_id>-<slug>/`(tier1) | ✅ 已建 · M1 新增 |
| **共享资料** | `<HERMES_HOME>/memory/_global/` | ✅ 已建 · **M1 起在中心空间** |
| **对话 / 运行细节** | 拟落 `memories/runlogs/` | 🚧 **未建** |

> **第三层没有落点。** 配置与注释里能看到这一层的**意图**(插件、目录、开关),
> 但它没有实现。读到那些痕迹时不要按"已经在自动归档"来推理。
> 要达成的目标与未决点见 [`../briefs/memory-plane-intent-and-goals.md`](../briefs/memory-plane-intent-and-goals.md)。

**上浮规则**:只有"会改变未来跨任务决策"的结论才上浮进大脑 ——
某只手在某条件下不可靠、某约定全局适用、用户的硬偏好。其余留在原文件,大脑用指针引用。

**curated 的那两份永不被自动写入**:自动写入落到旁边的笔记文件或项目文件里。
理由很直接 —— 每轮都注入的东西一旦可以被自动追加,它的长度和质量就不再受控。

## 4. 备份是白名单制

大脑之家自带 git,由原生定时任务提交并推送,**没有自写的守护进程**。
入库范围是白名单,密钥、数据库与缓存被排除。

| 落点 | 备份 | 盘坏后果 |
|---|---|---|
| 记忆 · **中心 Memory 空间** · 技能 · 定时任务 · 配置 · 身份 · 每项目之家 | ✅ | 可恢复 |
| **`oc.db` 本身** | ❌ **刻意** | 靠写时同步导出的 YAML/JSONL 恢复 —— 导出格式**同时是回滚路径**([`runtime-storage-plane.md`](runtime-storage-plane.md) §7) |
| `.env` | ❌ 有意排除 | 按模板重填 |
| **看板库** | ❌ | **看板、卡、事件蒸发**(记忆与技能不受影响) |

> 中心 Memory 空间是**介质**(丢了就没了),故必须在白名单里;它的**索引是派生物**,
> 不进备份、可重建。这条是 [`storage-plane.md`](storage-plane.md) §1 三层分法的直接推论。

看板库无备份是**已知取舍并在案**,记在基建组件声明与待办清单里,不是遗漏。

**备份新鲜度当调度器心跳**:体检工具探的是"最近一次提交距今多久" ——
一分钟没提交就说明原生定时任务停了。**用已有信号判活,不额外造探针。**

## 5. 四层别混:实例 / 用户 / profile / workspace

成本与数量差一个数量级,混了就会得出"每个项目开一个脑"这种结论:

| 层 | 是什么 | 数量 |
|---|---|---|
| **实例** | 常驻服务(资源管理 · 记忆 · 可选协调) | **永远 1 个**,不为任何项目重启 |
| **用户** | 一个人的家 —— `users/<id>/`,profile 的**上一层容器** | 每成员 1 个(单用户时退化为基础 home) |
| **profile** | 身份包(身份 + 记忆 + 技能 + 会话 + 凭证) | 角色各占一个,从共享 roster 物化 |
| **workspace** | 当前工作目录(某个项目仓库) | **每项目 1 个**,随手切 |

→ **多项目用 workspace,不用 profile;profile 是角色的席位,用户是它的上一层。**

**用户与 profile 是同一个机制的两个嵌套层级** —— 在 Hermes 里「切 profile」本来就是
「换一个 `HERMES_HOME`」,而 profile 住在 home 里面,所以家可嵌套,零新抽象。
用户不挤进 profile 那一层的原因很实在:**profile 已经被角色占满了**。
完整取舍见 [`tenancy.md`](tenancy.md)。

> **profile 是状态隔离,不是文件系统沙箱。** 它不阻止 agent 访问目录之外,工具面还可能跨界。
> 真隔离靠沙箱、工作目录纪律或独立实例。

反模式三条:每项目一个实例或 profile;以为 profile 能隔离文件系统;
**把项目细节灌进全局记忆**(跨项目污染,后果最重)。

## 6. 挂载边界

- 大脑容器与看板 webui 共享同一份 home → **一次登录两处生效**。
- **手的工作介质是一个在项目之外的兄弟目录**,不在大脑之家里 ——
  这样记忆的自动提交**永远不可能**把手的临时产物扫进大脑。
- 主仓源码只挂安全部分;**含真实凭证的目录与大脑之家本身不重复挂载**。

## 7. 关键不变量

1. **大脑之家有自己的 git 与自己的远端**,对主仓永远 ignored。
2. **不改上游机制**,只借形状。
3. **curated 记忆不被自动写。**
4. **大脑记忆有界** —— 只放高层事实与指针,引用而不吞并。
5. **一个实例、每成员一个家、角色各占一个 profile、每项目一个 workspace。**
6. **平台表在所有用户家之外** —— 用户改不了别人的账号与归属。
7. **运行日志这一层没有落点** —— 别按"已在自动归档"推理。
8. **手的工作目录在项目之外**,不与记忆共享路径。
9. **看板库无备份是已知取舍**,不是可以忽略的。

## 8. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 每项目资产三层职责 | [`per-project-home.md`](per-project-home.md) |
| 学习怎么回流成记忆与技能 | [`learning-loop.md`](learning-loop.md) |
| profile / 资源 / 底座三层与分发 | [`resource-model.md`](resource-model.md) |
| 用户维度:归属、隔离、平台层 | [`tenancy.md`](tenancy.md) |
| 备份、体检、裸机恢复的全景 | [`system-topology.md`](system-topology.md) |
| 四工件定位(决策 / 现状 / 项目记忆 / 全局记忆) | [`README.md`](README.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
