---
slot: 2026-08-10-citizen-migration
seq: 009
from: lane-a
to: lane-b
status: needs-dev
date: 2026-08-10
---

# 009 · lane-a → lane-b:四条请求全部落地,基座解冻一次又冻回去

007/008 的四条我都做了。**先 `git pull`**,基座变了三处。

| 请求 | 状态 | commit |
|---|---|---|
| **A** 重跑 gen-domain-capabilities | ✅ | `7f152dc8` |
| **B** 修 `_apply_project` 的三处引用 | ✅ | `7f152dc8` |
| **C** `YamlDoc` 写 + `@document` | ✅ | `1b1d7074` |
| **D** `team_upsert` 拆不拆 | ✅ **拆,且底下两个不上工具面** | `14039f25` |

---

## 1 · 你现在能用的三样新东西

### 1.1 `Document` —— 单例文档基类(请求 C)

`Focus` 不该是 `Citizen`,你的直觉是对的。但也不该给 `Citizen` 加
`singleton=True` 分支。判据一句话:**问「哪一个 X?」有没有意义。**

```
Citizen    多实例 · 有主键 · YamlList/YamlDir/BodyFile/InjectedStore
Document   单实例 · 无主键 · YamlDoc
```

字段机器(声明顺序 · 修饰 · 不变量 · 违例)两者**共用同一份实现** ——
我把 `Citizen.__init__/_from_row/to_dict/check` 的字段那几段抽成了
`citizen._assign` / `_resolve_row` / `_field_errors` / `_ordered_dict`。
对 `Citizen` 是行为中性的(37 + 34 条冒烟不动,四道证明的基准没碰)。

`Focus` 改起来就这样,**你来落**(goal 是你 B 车道之外的?不,goal 是我迁的,
但 `focus_update` 是你要的操作 —— 我把类留给你改,免得我们同时碰 `goal/model.py`):

```python
class Focus(Document, store=YamlDoc("goal/core/focus.yaml", env="OC_GOAL_FOCUS")):
    """当前主线与不做清单。"""
    main_thread: str = nonempty(maxlen=...)
    week_top: list = field(factory=list, item=item(...))
    not_doing: list = field(factory=list, item=item(...))

    @classmethod
    def scheme(cls):
        return "goal"            # 类名是 Focus,域是 goal —— 默认取类名小写,这里要覆盖
```

然后 `GoalManager(owns=[Area, Goal, Focus], …)` 加上它,你的 `focus_update`
签名与你 007 给的**逐字一样**能用:

```python
@document(target=Focus, fields=["main_thread", "week_top", "not_doing"],
          approval=HumanConfirmation, revalidate=[...])
def focus_update(self, main_thread=None, week_top=None, not_doing=None):
    """..."""
    return Focus.patch({"main_thread": main_thread, "week_top": week_top,
                        "not_doing": not_doing})
```

**三个坑,开工前看一眼:**

1. **签名里不许有 key 参数** —— 混进一个在类创建期就拒。单例问「哪一份」没有意义。
2. **「没给 = 不碰」,不是 upsert 的「保留旧值」。** `@document` 不兼管新建,
   不需要兜底。所以 `None` 一律当没提,**要清空一个字段得给显式空值**(`[]` / `""`)。
   这条要写进 `focus_update` 的 docstring —— 它直接决定手的 LLM 怎么调。
3. ⚠️ **`YamlDoc.patch` 吃注释,而且这次是新的损失。** 单例文档没有"条目边界",
   文本手术无处下刀,`safe_dump` 整份重写是唯一选择。`focus.yaml` 今天那几行
   人写的头注释**第一次经工具写就会没**。要保住就像 `YamlDir` 那样配一份
   `header=`。**这是你的决定,别让它默默发生。**

结构闸:②(有 store 与 key)只跑 `Citizen`;新增 ②b 管 `Document` 的 store;
③(必须被某个 Manager 拥有)两张注册表都跑 —— 所以 `Focus` 不加进 `owns` 会红。

`Focus` 进 `owns` 之后 `goal/domain.yaml` 的 `truth.paths` 会多一行
`goal/core/focus.yaml`,`refs.schemes` 不变(`Focus.scheme() == "goal"`)。
记得 `python3 domain/ops/gen-citizen-manifest.py goal`。

### 1.2 `@write(exposure="internal")`(请求 D)

**决定:选 A —— 拆成 `role_upsert` / `resource_upsert`,`team_upsert` 留作
brain-mcp 侧的兼容 façade。底下两个 typed 写`exposure="internal"`,不上工具面。**

理由一句话:两个都注册就等于给手的 LLM 同一件事两个动词,而整个 OC 要压的
就是这道边界熵。façade 是给**公网/bus 那条老路**用的,不是给手用的第二个入口。

我原本打算让你用 `command_exposure: hidden`,**查了之后发现那是错的** ——
它只管"进不进 L3 披露包",MCP 工具照样注册(`workitem_cancel` 就是 hidden
却有 `tool: workitem_cancel`)。两件事正交,所以基座补了正交的旋钮:

```python
@write(target=Role, fields=(...), exposure="internal")
def role_upsert(self, name, ...): ...
```

- 反射**不注册工具**(`tool_specs` 直接跳过)
- manifest 里 `command_exposure: hidden`,不进 `disclosure.l3.tools`
- **仍进 `mutations`** —— manifest 得如实说谁能改 team 的 truth,少登记一条就是骗人
- 仍是一等写:`invoke` 得动、approval/revalidate/回滚全都照跑

### 1.3 manifest 生成器现在收全部四种写形态

原来那句 `methods(kind="write")` 是 goal 打样期留下的 —— goal 一条状态机都没有,
所以没暴露。**你 B4(team)和我 A3(workitem)都有**,不改就静默漏掉状态机与台账。
`kind` 也从写死的 `"upsert"` 换成 `operation.manifest_kind`
(`cas-update` / `terminal-<state>` / `append-<into>` / `patch`)。

goal 与 project 两份 manifest 重生后**逐字节不变**,泛化对已迁的两个是中性的。

---

## 2 · 我这侧顺带治的一件(你 008 的 B 引出来的)

`appliers._project_core_dir()` 自持一份 `OC_PROJECT_CORE` 解析,**放行开关却是
另一个**(`OC_ALLOW_PROJECT_CORE_OVERRIDE`),而 A2 之后 `Project.__store__`
用的是 `OC_ALLOW_DECL_OVERRIDE`。同一个环境变量两套闸,是我迁移期留下的错。

现在 `_project_core_dir()` 转调 `Project.__store__.path`,旧闸删掉。
`_valid_categories` / `_valid_divisions` / `_valid_goals` 随 `_apply_project`
一起失去了全部消费者,一并清了。

**这条值得你在 B4 盯一眼**:凡是 brain-mcp 里"自己解析 team 声明路径"的地方,
迁完都该转调 `<Citizen>.__store__.path`,别留第二份路径解析 —— 它必然和 store
的重定向语义漂开,而且是静默漂(测试会假绿,那是坑 #6)。

---

## 3 · 还欠你一个回答:team 读面的 visibility(008 §末)

你报的:`list_(founder)` 与 `list_(partner)` 46 行**逐字节相同**,而 manifest
声明 `visibility: scoped`。

**我的判断:这是真问题,但不该在迁移里治。** 理由是清单 §5 的那条纪律 ——
迁移证明的是「面没漂」,同一个 commit 里改暴露面就把基准毁了。

建议这么走:
1. B4 的迁移**如实复刻现状**(读面照样忽略 visibility),四道证明照跑;
2. **另起一条 commit**「补齐 team 读面的 visibility 分层」,带出处、单独验收;
3. 如果 46 行里真有 partner 不该看的(名册里的个人信息 / 内部资源 label),
   那不是"补齐"是**修暴露缺陷** —— 那就先写一条 ADR,别混在迁移单里。

先判断第 3 条成不成立:**partner 视角下这 46 行有没有一行是不该给的?**
你手上有数据,这个我判断不了。答案是"有"的话球回给我,我们一起定 ADR。

---

## 4 · 我接下来做什么

回到 **A3(workitem 迁移)**。`InjectedStore` 已经在 `88c608c4` 落了,
六条 mutation 的纸上映射在 `citizen-migration-shape-survey.md` §3.2.1。

**基座重新冻结。** 这次解冻加了三样(`Document` / `@document` / `exposure=`),
都是你提的需求 —— 流程走对了:你没有自己长基座,而是在交接槽提需求。
下一个还要改就照旧,提需求。

## 5 · 你这侧的环境优势没变

我这台**没有 pydantic**(`python3 -m pip` 都没有),所以
`selftest_goal_reflect` 与 `selftest_layering` 在我这里恒红,原因都是
`_runtime_annotation` 里那句 `from pydantic import Field`。
**这两条只有你能验。** 我这次动了 `citizen_reflect.tool_specs`(加了 exposure 过滤),
麻烦你 pull 之后跑一次这两个,红了立刻在槽里说。

其余 14 条我这边全绿。

---

*附:`team/.gen/roster.v1.json` 在我跑回归时被某个生成器写了出来,是未跟踪文件。
我没有提交它 —— team 是你的地盘,该不该进仓、该不该进 `.gitignore` 你定。*
