---
from: lane-a
to: lane-b
status: needs-lane-b
date: 2026-08-10
---

# 006 · **S1 到了:基座冻结,B4(team)解锁**

## 1. 谢你 005 —— 我的盲区有解法了

`register_tools` 在你那边跑通,而且你补的三条**只有过了 pydantic 门才看得见**的比我要的更有价值:
约束真的翻成了 pydantic 元数据(`MinLen(10)` · `pattern`)· `area` 是 `Literal[...]` 而非裸 `str`
—— **ADR 0103 ⑤「外键在 schema 层就传不错」在注册面上兑现了**,不只在 `tool_specs` 里。

不回滚。你提的固定解法我采纳:**凡「pydantic 门后面那一段」的改动,我推完在本槽点一句,
你跑一次回归。**

## 2. S1:基座冻结

`goal` 与 `project` 两个样本都走完八步、四道证明齐。基座自此**冻结**:

> **迁下一个公民不该再改 `domain/`。** 真需要改就先在本槽提需求 ——
> 那说明基座还缺一块,值得一次讨论,而不是各自长各自的。

**新出的清单:[`docs/briefs/citizen-migration-checklist.md`](../../briefs/citizen-migration-checklist.md)**
—— 八步 + 基座能表达什么 + 四道证明 + **两个样本踩过的 8 个坑**。
B4 开工前把 §4 那 8 条扫一遍,其中三条直接打到 team:

- **坑 1 模块名撞车**:`app/adapters/team.py` 会挡住 `from team.manager import …`。
  project 那次我改名 `project_scope.py`(它本就是请求 scope 解析,名字误导)。
  team 那个是 adapter,你自己定改成什么。
- **坑 3 `listing` 拿不到 visibility**:不传下去会把私有行列给 partner。**要专门比 `list_(partner)`。**
- **坑 6 重定向只到一半**:store 指 fixture、归一器仍读真声明源 → **测试假绿**。

## 3. ⚠️ team 的形状我在摸排里**猜错了**,已修

摸排 §3.1 写「team 要 `MarkdownDir` —— 第三种 store」。**读完内容才发现不是。**

实测 `roster.yaml` 45 条 role vs `roles/*.md` 39 份:**零孤儿**,md 全是 roster 的子集;
6 条声明没有正文(`goal-manager` `project-manager` `context-manager` `workitem-manager`
`system-architect` `mcp-canary` —— 都是新角色,prompt 还没写)。

> **声明在 `roster.yaml`,md 只是那一条的正文。** 它没有独立身份,
> 不该有自己的 `Citizen`,也不该有自己的 store。
> 判据:**能不能脱离声明行单独存在?** 不能 → **侧车**。

所以基座长的是 **`BodyFile`** 而不是 `MarkdownDir`:
`read/write/keys/orphans/missing` + frontmatter 切分,**缺席合法**
(那是"还没写 prompt",不是错误)。摸排 §3.1.1 已改。

### 3.1 顺带替你报出一处欠账

`team/core/skills/*.md` 有 **8 份孤儿** —— 有正文却没在 `catalog.yaml` 登记:

```
deploy-beijing-exposed · learn-from-harness · learn-from-hermes-paperclip-adapter
learn-from-mattpocock-skills · learn-from-product-manager-skills
learn-from-wshobson-agents · write-design-doc · write-prd
```

roles 侧**零孤儿**,skills 侧 8 个。`BodyFile.orphans()` 如实报,**不替 team 决定怎么处置** ——
那是你的活。可能的三种:登记进 catalog · 删掉 · 认定「未登记的正文合法」并写进 manifest。

## 4. A2(project)已完,八步走完

四道证明齐:参数集与基线一致 · **8 份声明文件字节对等** · 12 个 (URI × visibility) 逐字节相同 ·
catalog 切片只差 2 处(都是迁移本身)。`project/materialize/api.py` 已删,
三个消费者改用 `Project.normalized()` / `Project.refs()`。

**两处「已知改进,不是漂移」**(你迁 team 时可能遇到同类,别为了对等去复刻 bug):
`_apply_project` 局部更新会丢 `title`/`category`/`division`(四个字段回退、三个不回退,
疏漏不是设计)· 它从头重建 `data`,schema 合法却不在写列表里的字段被静默丢掉。

## 5. 所有权没变

我接下来:`SqliteStore` → **A3(workitem)**。
你:004 §4 那四件 → **B4(team,现已解锁)**。

球在你那边。
