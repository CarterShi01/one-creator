---
doc: reference
title: "运行时抽象轴(agent 分辨率的编译产物结构)"
status: external-package
summary: "一次执行怎么被组合出来:一个常驻实例 + 五条正交轴(接入模式/profile/workspace/手/router)+ WorkMode 交点 + 记忆两层横切"
last_reconciled: "2026-07-27"
---

# 运行时抽象轴(agent 分辨率的编译产物结构)

> ⚠️ **本章不是全局分层总览。**(2026-07-27 归位,ADR 0076)
> OC 的顶层概念层级见 [`docs/design/20-modules/modules.md`](design/20-modules/modules.md)(canon)。
>
> **本章是那一层的对偶**:同一批声明(领域/目标/项目/能力)编译出两路输出 ——
> 编译给**人**的那一路是座舱界面([`design/30-interfaces/cockpit.md`](design/30-interfaces/cockpit.md)),
> 编译给 **agent** 的那一路就是本章描述的结构。两路共享同一批声明形参。
>
> 一句话:**一个常驻实例,上面挂若干条能独立拨的正交轴;profile 和"手"相交处用 WorkMode
> 物化成各自配置;记忆横切成"跟你走 / 跟项目走"两层。**
> 整套是"一个脑、按维度组合出无数工作态",而不是"为每种活起一套系统"。

配套细节:[docs/design/README.md](design/README.md)(工作原则)、[docs/workmode-pattern.md](workmode-pattern.md)、
[Notebook Authority](../oc_app/modules/notebook/README.md)。Notebook 不再对应 Project；交互身份是可深层选择的
`team/notebook-editor`，专属实例只经 OC MCP 操作 Authority。

---

## 一、先分清三种东西(关键)

很多"层"其实不是上下级,而是**能独立拨的正交维度**。混在一起就乱。分三类:

- **常量**:只有 1 个、不随别的变 → 地基。
- **正交轴**:能独立拨、互相相乘 → 真正的"维度"。
- **交点 / 横切**:不是新轴,是几条轴**相交处被物化出来的东西**。

---

## 二、正交轴(独立拨盘)

| # | 轴 | 拨它 = 换什么 | 例 |
|---|---|---|---|
| ① | **接入模式** | 要不要大脑参与 | 经大脑 ↔ **pure-chat**(绕过大脑直连计量 router) |
| ② | **profile(身份/role)** | 戴哪顶帽子:SOUL+记忆+skills+凭证 | architect / researcher |
| ③ | **workspace(cwd)** | 在哪个 repo 干活；受管 Authority 可不暴露 cwd | monge-ai / one-creator / Notebook 经 OC MCP |
| ④ | **手(hand)** | 派给哪个执行器 | Claude Code / Codex / PPT手 |
| ⑤ | **router/provider** | 底层用哪个模型 + 计量 | cli-proxy-api → tc-code / opus |

正交 = 任意组合都成立:同一个 profile 能在任意 workspace、驱动任意手、走任意 model。

---

## 三、不是新轴的两个东西

- **WorkMode =(profile × 手)的配置交点**。它**不是第六条轴**,是让"profile 这条轴**真正作用到手上**"
  的那个函数:`(role R, hand H) → profiles/R/H-config`,机制上就是 `CLAUDE_CONFIG_DIR=$HERMES_HOME/<手>`。
  没有它之前,profile 只区分**大脑**,手是共用配置;有了它,手也按 role 分叉。详见
  [docs/workmode-pattern.md](workmode-pattern.md)。
- **记忆 = 横切两层**,按"**跟谁走**"切:全局/共享(跟你/profile)↔ 每项目/隔离(跟 workspace)。
  冲突时项目层优先。

---

## 四、整张抽象图

```
触发源(你 / kanban / cron)
   │
①─┤ 经大脑?
   │   └─No─→ pure-chat ───────────────→ ⑤ router(计量)→ model
   │ Yes
   ▼
╔═══════════════════════════════════════════════════════╗
║ Hermes 实例     【常量:永远 1 个,常驻,不为项目重启】 ║
║   │                                                    ║
║ ②└ profile(帽子:身份/记忆/skills/凭证;状态隔离)      ║
║      │                                                 ║
║ ③   ├ workspace(cwd:在哪个 repo 干活)                 ║
║      │                                                 ║
║ ④   └ 派给手(CC / Codex / …)                          ║
║          │                                             ║
║  ★交点   └ WorkMode =(profile × 手)的实际配置          ║
║              CLAUDE_CONFIG_DIR = $HERMES_HOME/<手>      ║
║              └ 该手在该 role 下的 plugins/skills/凭证   ║
╚═══════════════════════════════════════════════════════╝
   │
⑤  ▼  router / provider(cli-proxy-api:路由 + 计量)
   ▼
  model(tc-code / opus / …)

横切:记忆
  ├ 全局/共享(跟 profile/你走): hermes-home/memories(USER/MEMORY/runlogs)
  └ 每项目/隔离(跟 workspace 走): 项目 repo 内(代码/决策/AGENTS.md)
```

---

## 五、为什么"轴相乘"但系统不爆

轴是相乘的(②×③×④… 概念上 N 个状态),但**实现成本是次线性**的,因为各层"实例化"代价不同:

| 层 | 加一个的代价 | 乘不乘 profile |
|---|---|---|
| 实例 | —(恒为 1) | — |
| profile | 几个配置文件(目录) | — |
| WorkMode 的 **shim** | **0 运行时**(exec 跳一下);**一工具一个** | **不乘**(同一 shim 服务所有 role) |
| WorkMode 的**配置目录** | 磁盘(插件实体几 MB) | 乘(但只在真用到的角色建) |
| 手的进程 | 看你并发跑几只(kanban 控) | 与 WorkMode 无关 |

→ 真正会涨的只有**磁盘**(每角色一份插件)和**每会话 token**(每只手加载了什么);
而 WorkMode 的隔离恰恰把 token 那笔账**按角色摊开**，不让 architect 替某个专业角色的插件买单。
