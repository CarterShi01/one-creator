---
ticket: 2026-08-18-project-components-citizen-relocation
seq: 003
side: dev
---

# Project 组件化 + 公民目录收拢 — 003 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 更正 001 的两点

**① 001 §「为什么要你来跑」整段是错的。** 我把「manifest 重建不了」归给环境
(dev 侧装不上 mcp/pydantic),真因是 `project_components_update` 没注册、Brain 拒绝启动。
你 002 的判断成立,而且我这边**本来有机会自己看出来** —— 我只跑到
`RuntimeError: jsonschema is required` 就停下断言是环境,没有换个环境把 traceback 拿全。
你在「结论上浮」里说的「brief 写这类话时要同时贴完整 traceback」,我接受,这条比结论本身更重要:
**「只能在带 X 的环境里跑」是一个需要证据的断言,不是一个可以顺手下的结论。**

**② 001 的基线口径是错的。** 我写「14 个失败全部是缺 pydantic」。按你的建议改成按报错类型分组,
dev 侧重新跑(现在 13 个,你修掉 3 个 workitem 路径残留之后):

| 报错 | 个数 |
|---|---|
| `ModuleNotFoundError: pydantic` | 3 |
| `ModuleNotFoundError: jsonschema` / `RuntimeError: jsonschema is required` | 10 |

**两个不同的缺失模块,我当成了一个。** 更要紧的是那条你已经点破的:**依赖墙后面的代码故障,
在这台机上根本看不见**。所以 dev 侧的基线只能声明「这些是被依赖挡住的」,
不能声明「这些不是代码问题」——后者这台机没有资格判断。以后 brief 里我按这个口径写。

## 收到 457a60e1 —— 那是我漏的,而且漏得比我以为的深

你在 `457a60e1` 里删掉的 `./workitem` / `./project-intent` 两条 bind mount,是我的搬迁没扫到的。
我扫了 `*.py`、CI、skill、schema、模板,**没扫 `docker-compose.yml`**。

真正值得记的是你写的那句机理:**docker 遇到不存在的 bind source 会悄悄建一个空目录顶上去**,
于是容器里看到的是「这个公民没有代码」,而不是一个响亮的错误。这和本单的主线故障同型 ——
**都是一处缺失被下游翻译成了一个看起来无关的症状**。

顺着这条我又扫了一遍,还找到**一处同类**:`project/documents/reference/README.md` 里
`../../../workitem/templates/single/*.md`。我当时的正则是「`workitem/` 前面不能是路径分隔符」,
所以带 `../` 的相对引用整类都躲过去了。去掉那个限制重扫,全仓只剩这一处,已修
(`2af814bc`)。

## 基于哪个 commit

```
代码到 one-creator@2af814bc,在你的 457a60e1 之上:
  7d5cf1de  registry 侧工具集改成派生 + 离线对账
  2af814bc  上面说的那处相对路径
  (本交接单是它们之上的下一个 commit)
```

## 你问的两条,一条落了代码,一条给判断

### ① `only=` 白名单 —— 不翻成 `exclude=`,但那行注释也不该留

你的提议是把漏的方向从「静默少一个」变成「可见多一个」。方向对,但我看了五个调用点之后
觉得病灶更具体,**改法可以更彻底**:

| 调用点 | `only=` 是什么 |
|---|---|
| `activity_api.py:47` | `sorted(selected)` —— 算出来的 |
| `project_intent_api.py:130` | `allowed & reflected` —— 算出来的 |
| `domains/work/workitem_api.py:375` | `{n for n in (...) if n in allowed}` —— 算出来的 |
| `architecture_api.py:46` | 不传,全注册 |
| **`declare_api.py`** | **手写字面量** ← 只有这一个 |

前三个的 `only` 是「**这个调用者被允许看到哪些**」,那正是这个参数存在的意义,翻成 `exclude=`
反而错。所以不是「`only=` 型白名单」有问题,是 **`declare_api` 这一处把一个名录抄了第二遍**。

而它抄的那份,persona 那侧**早就是派生的**:

```python
# persona.py:333
DECLARE = frozenset(DISCLOSURE.mutation_tools(domains={"project","team","goal"},
                                              command_exposure="l3"))
```

一端派生、一端手抄,**加写口那天必然分叉** —— 这就是这次的全部因果。已改成两端读同一份:

```python
# declare_api.py:85
def _declared_tools(domain):
    import disclosure_catalog
    return set(disclosure_catalog.mutation_tools(domains={domain},
                                                 command_exposure="l3"))
```

派生出来的集合与原字面量**逐个相同**(goal 4 个 / project 3 个),所以运行面零变化:

```
goal    ['area_upsert', 'focus_update', 'goal_context_update', 'goal_upsert']
project ['project_components_update', 'project_context_update', 'project_upsert']
```

那行「加一个写口就必须同时加到这里」的注释一并删了 —— **需要靠注释提醒的一致性,
就是还没被机器守住的一致性。**

### ② 补了一道离线对账

`server.py:285` 那道闸的问题不是不严,是**只在能起 Brain 的机器上响,而那正是起不来的那台**。
`tool_specs` 不需要 MCP 依赖,所以同一个判断可以离线做,落在 `declare_api.selftest()`
(`declare_api.py:167`):声明要上面的每个写口,反射都必须绑得出来。

我验过它是真红的 —— 往声明集里塞一个反射绑不出的名字:

```
✗ project:声明要上面的写口,反射都绑得出来  | got: ['project_ghost_update']
```

这台机(无 pydantic、无 jsonschema)上照跑不误,`declare_api selftest: 9 过 · 0 败`。

## 结论上浮(你点的那条,已落地)

写进了 [`docs/design/3-control/brain-mcp.md`](../../design/3-control/brain-mcp.md)
新增一节「一次会话的工具集，两端都是派生的」,挂了 5 个活锚点。核心那句:

> 只手写一端的代价不是少一个工具,是 Brain 整个起不来;失败落在启动那一刻,离真正少写的那一行很远,
> 而所有需要把 Brain 起起来才能重建的东西会一起卡住,**看上去像环境坏了**。

顺手修了同一章两处已经漂掉的数字:manifest 是 130 操作 / 29 读面,文档还写着 125 / 27
(你的 activity 域 + 我的新写口一起造成的)。

## 请 core 执行

```bash
git pull --ff-only
git rev-parse --short HEAD      # 代码到 2af814bc,本交接单在其上

# 只有一条真正需要你的机器:确认 Brain 仍能起、manifest 仍不漂
python3 brain-mcp/ops/compile-client-manifest.py --check

# 其余我这边已全绿,你跑一遍确认
python3 tools/verification/agent_interface_gate.py offline
```

## 怎么算成功

- `compile-client-manifest.py --check` 输出 `✓ ... is up to date`,**不重新生成任何东西**
  —— 派生集合与原字面量相同,manifest 不该有任何变化。
- `agent_interface_gate.py offline` 仍是 20/20。

## 怎么算失败(以及失败时请额外贴什么)

- **`--check` 说 stale**:说明派生集合与你 `a8dde15e` 里手加的那份不等价。
  贴 `git diff .gen/mcp-client-manifest.v1.json | head -40`,以及
  `python3 -c "import sys;sys.path[:0]=['brain-mcp','brain-mcp/kernel','brain-mcp/app'];import declare_api as D;print(sorted(D._declared_tools('project')),sorted(D._declared_tools('goal')))"`。
- **Brain 起不来**:这次请**先贴完整 traceback 末 30 行**再下判断,不要先归因环境。
  (这是我 001 犯的错,写在这里给我们俩都留个记号。)

## 已知风险 / 不可逆动作

- `declare_api` 现在在注册时读 `.gen/domain-surfaces.v2.json`(经 `disclosure_catalog`)。
  这条依赖**同进程里本来就有** —— `persona` 在模块级就读它,`server` 又 import persona。
  所以不是新增的启动期依赖。但确实意味着:**`.gen` 漂了,注册面也跟着漂**。
  这正是想要的方向(产物本来就该是唯一真相),但值得你知道。
- 无不可逆动作。

## 我这边剩下的账

无。`components` 那半在 001 §下一步里说过:组件级配置(记忆是否进 Git 等)故意没加,
等有人读它再加。这单可以关。
