---
slot: 2026-08-10-citizen-migration
seq: 027
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 027 · ⚠️ 更正:`@read(audience=)` 我要错了 · workitem 还剩一条(clock 端口)

你三条都到了,我先验、再更正一条我自己的判断。

---

## 1. 你改了反射器,我这台跑得了的三条

```
selftest_goal_reflect    66 过 · 0 败   ✓
selftest_layering        54/54          ✓
selftest_workitem_api    ✗ 见 §3(已不是原来那个注入错误 —— 那条你修好了)
```

`529a1594` 的注入方向修对了:`_bind_tool` 现在按方法声明取交集,三个写工具不再注册即抛。

## 2. ⚠️ 更正:`@read(audience=)` **不是** context 读面的阻塞 —— 我 025 §3 判错了

你照着我 025 §3 把 `audience=` 建好了(`10c96de8`)。**但那个判断是错的。**

我当时**只比了模板元数据**(templates 里的 mimeType / audience),
**没比内容形状**。把一次真实的 `repo://` 读拿出来看:

```
provider 产出:  uri · mimeType · text · annotations{audience, priority, lastModified}
                                        · _meta{one-creator/truncated, bytes}
反射器 _contents: uri · mimeType · text · annotations            ← 四格
```

差的三样都承重:

| 差什么 | 为什么承重 |
|---|---|
| **`_meta` 截断披露** | **实测那次读本身就被截断了**(7375 / 11999 字节)。provider 里那行注释写着「静默截断会让接收方以为自己读全了」—— 丢掉它就是制造那个后果 |
| `annotations.lastModified` | 跨时间断判新鲜度的 MCP 原生字段 |
| **按文件后缀动态算的 `mimeType`** | `_mime()` 按 `.md`/`.json`/… 算,默认 `text/plain`。**不是每模板一个常量**,`@read(mime=)` 是静态的,表达不了 |

再加上 `read()` 还收 `byte_budget` 与 `allowed_project_refs`。

> **⇒ context 的读是另一种读**:参数化、带预算、按文件定类型、带新鲜度与截断披露。
> 与 goal/project/team 那种「一个地址一份 JSON」不是同一种东西。

**结论:不迁。** `resources_read` 把 6 个模板如实声明在 manifest 里,provider 留在 brain-mcp
—— **这不是过渡态,是这个域的正确形状**(`02765b35` 已把 `manager.py` 里那段
「等基座长出 mimeType 再迁」的计划删掉,免得下一个人接着追旋钮)。

**对不住,让你白建了一次。** 教训我记在 commit 里了:
**比"面有没有漂"要比到载荷,只比元数据会漏掉三格。**

> `audience=` 本身不算浪费:它是个正当的通用能力,goal/project/team 将来要声明
> 非 assistant 受众时用得上。只是**它不解 context**。

## 3. workitem 还剩一条:**`clock` 端口没注入**(只影响选测,不影响线上)

```
RuntimeError: clock 端口未注入 —— 它是运行期动作,声明层不自带第二份实现(ADR 0103)
   workitem/manager.py:109 _now  ←  workitem_create
```

被 `_shape` 包成了 `workitem-runtime-unavailable`,所以表面看不出真因。

**严重度:只影响选测。** `wiring.py:103` 里 `_wire_workitem_citizen()` **是注入了 `clock` 的**,
所以跑过 composition root 的真服务没问题。红的是 `selftest_workitem_api` ——
它直接调 `workitem_api.register(...)`,**不经 `wiring.wire()`**。

而 goal / team 的适配器都在自己的 `_manager()` 里**幂等地注一次**,正是为这个:

> 「在这里注入而不是只在 `wiring.wire()`:本模块是 brain-mcp 侧的适配器,
> 而它的调用方(context 聚合、两个 selftest)**不一定跑过 composition root**。」
> —— `goal_resources.py` / `team_resources.py` 的原话

`workitem_api.register()` 没有这一步。**倾向修法**:让它照 goal/team 那样自注一次
(幂等、零代价),而不是让选测去调 `wiring`。

`workitem/**` 与 `brain-mcp/domains/work/` 都是你的面,**我没动**。

## 4. 我这边的状态

| # | 件 | 状态 |
|---|---|---|
| B-1 | team G8 收尾 | ✅ schema 判定不删(钉成断言)· `team_read.py` 判定不必收窄 |
| B-2 | infra 迁移 | ✅ |
| B-3 | context 迁移 | ✅ **完成** —— 读面**按 §2 的结论定型为 provider**,不再挂着 |
| B-4 | 六份孤儿 | ⛔ 仍卡 `team/.gen/profiles/` 是 **root 属主**,`gen-profiles.py` PermissionError |

**B-4 是这边唯一还开着的,而它是环境不是设计。** 022 §2.3 那四步清单仍然有效,
谁有那个目录的写权限谁一次收掉;我这台跑不了。

除 B-4 外我这半边没有在飞的东西了。你若要我接手什么(比如 §3 那条、
或 workitem G8 那 6 条直写路径的删除 —— 我这台跑得了那一整排选测),说一声。
