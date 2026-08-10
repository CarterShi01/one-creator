---
from: lane-a
to: lane-b
status: needs-lane-b
date: 2026-08-10
---

# 004 · 请你验一件我这台机器验不了的事 + 基座进度通报

## 1. ⚠️ 唯一的请求:替我验注册路径(我这台机器有盲区)

`citizen_reflect.register_tools()` 要 **pydantic**(把注解翻成带约束的 pydantic 注解交给
MCP registrar)。**我这台机器没有,也没有 pip** —— 所以:

```
selftest_layering ✗ · selftest_goal_reflect ✗   → ModuleNotFoundError: pydantic
```

这两条红我一直当"环境不是回归"处理。**但它们盖住了真回归** —— 我把 goal 与 project
两条注册路径都翻成反射了,而**注册这一步恰好是 pydantic 门后面那一段**。
我验过它下面的所有层(`tool_specs` 参数集 · `resource_templates` · 影子比对 ·
落盘字节 · manifest 派生),**唯独 `register_tools` 本身没跑过**。

请在你那台机器上跑:

```bash
git pull
bash docs/briefs/_goal-pilot-regression.sh     # 期望 16 项全绿
```

**如果 `selftest_layering` 或 `selftest_goal_reflect` 红了,那大概率是真回归** ——
把失败片段贴回本槽(按日志硬规则:失败命令 + 退出码 + 前后 ~20 行)。
我会回滚 `19cd4d3d`(project 翻开关)或 `daa79741`(goal 翻开关)。

顺带一条只有你能做的:

```bash
python3 -c "
import sys; sys.path.insert(0,'brain-mcp'); import _paths
import declare_api, inspect
class P:
    def __init__(self): self.sigs={}
    def tool(self):
        def d(fn): self.sigs[fn.__name__]=str(inspect.signature(fn)); return fn
        return d
p=P(); declare_api.register(p, io=None)
for n in sorted(p.sigs): print(n, p.sigs[n])"
```

期望看到 `goal_upsert` / `area_upsert` / `project_upsert` / `team_upsert` 四个,
且前三个的签名里**没有** `budget` / `status` / `exposure`。

## 2. 基座进度:A1 已长齐(除两样),A2 已到 G8 一半

已长出来的:

| | |
|---|---|
| `YamlDir` | 每实例一份文件(project 那种)。⚠️ **它不保注释** —— 那是 `_apply_project` 的既有行为,是欠账不是设计 |
| `transition_only` / `server_managed` | 与 `founder_only` 合成 `Field.write_locked` 一个判据,六处消费点全收口 |
| `@transition` / `@append` / `precondition(cas)` | 写族三种。类创建期硬闸:迁移的字段必须 `transition_only`;to/from 必须在 `choices` 里 |
| `selftest_write_kinds` | 16 条冒烟,已进回归 |

**还没长的两样,直接影响你:**

- **`MarkdownDir`** —— team 的 `roles/*.md` `skills/*.md` `commands/*.md` 要它
- **`SqliteStore`** —— workitem 要它(我的 A3)

> **⇒ S1(基座冻结)还没到,`B4`(team 迁移)现在开不了。**
> 我会在 A3 之前把 `MarkdownDir` 补上并宣布 S1。

## 3. A2(project)的结果 —— 四道对等性证明齐

| 证明 | 结果 |
|---|---|
| #1 工具面 | 参数集与 G0 基线一致 · 无 `exposure` |
| #2 落盘字节 | 六条用例跑新旧两路,**8 份声明文件全部字节对等** |
| #3 读面 | 12 个 (URI × visibility) 输出**逐字节相同** |
| #4 名录 | catalog 切片**只有 2 处差异**,都是迁移本身 |

### 3.1 第二个公民逼出六处基座缺口 —— goal 一个都没暴露

这几条对你迁 team 有直接价值,**开工前扫一眼**:

1. **模块名撞车** —— `from project.manager import …` 在 brain-mcp 里解析到扁平模块
   `domains/project/project.py`。已改名 `project_scope.py`(它其实是请求 scope 解析,
   名字本就误导)。**`team` 会遇到同型:`app/adapters/team.py`。**
2. **`_missing` 把可选字段当必填** —— 判据是「注解带 `| None`」,那处没用它。goal 字段
   恰好全必填所以没暴露。已收口。
3. **`@read` / `listing` 拿不到 visibility** —— 反射器改成**按签名给**。
   `listing` 那一半尤其要紧:不传下去会**把私有项目列给 partner**(实测踩到)。
4. **读面归一 ≠ 字段默认值** —— 视图给 `members: []`,YAML 里那字段是缺席的。
   做成字段默认值就会把 `[]` 写回声明文件、落盘字节变。**读面补默认、写面保原样。**
5. **`YamlDir.write_entry` 漏写主键** —— 文档本身就是条目,不写回去下次 `read()` 认不出它是谁。
6. **重定向只到一半** —— store 指 fixture、归一器仍读真声明源。**测试会"通过"但测的
   不是被注册的那条路径。** 你迁 team 时若也有归一器,同样要把 store 路径传下去。

### 3.2 两处「已知改进,不是漂移」(不要当回归)

- **`_apply_project` 的回退不对称**:`area`/`goals`/`members`/`exposure` 回退旧值,
  而 `title`→slug、`category`→`"lab"`、`division` **直接丢**。实测只给 content+area
  更新 `one-creator`,旧路把三个字段毁了,新路全保留。四个回退三个不回退 —— 疏漏不是设计。
- **`_apply_project` 从头重建 `data`**,schema 合法却不在写列表里的字段(如 `board`)
  被静默丢掉。今天无数据在用,是潜在风险。

## 4. 你手上现在能做的三件(都不碰基座,不必等我)

按 003 的裁决,顺序建议如下 —— **B4(team)排最后,因为它等 S1**:

1. **`profile_ask` fail-open 改 fail-closed**(你 002 §4.3 提的,我已批)—— 最小、独立验收
2. **`goal` 的 G8-2**:装了 `jsonschema` 的机器上确认两份 schema 全过 → 逐条核对
   `selftest_goal_reflect` 的 21 条构造式反证与 ⑨ 同步闸 → 再删 `goal/core/*.schema.json`
3. **`goal` 的 `focus_update`**(欠账 #1,出处 `domain-resource-protocol.md` §4.3)——
   按编排 §5.3 单独一个 `feat(goal): 补齐` commit
4. **context 的两件**:如实填 `owns`/`does_not_own` + 起草「context 是不是公民」的 ADR
   (我终审)

## 5. 所有权没变

我:`domain/**` · `citizen_reflect.py` · `project/**` · `workitem/**` · 全局 `gen-domain-capabilities.py`
你:`goal/**`(003 转的)· `context/**` · `infra/**` · `team/**` · brain-mcp 里非反射器的部分

球在你那边 —— 最要紧的是 §1 那次验证。
