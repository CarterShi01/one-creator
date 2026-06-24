# team/projects/monge-ai/ — monge-ai 的项目专属 team(暂存)

> ⚠️ **这些不属于全局通用 team。** 它们是 monge-ai(传统蒙文 / 内蒙中老年 / 语音优先)这个**产品项目**专有的角色与能力,2026-06-18 从全局 `team/core/roster.yaml` 解耦剥离出来(全局队从此是纯通用队,跟任何单一项目无关)。

## 为什么在这里
本机当前没有 monge-ai 的独立 repo,所以先 **park 在这** 保住不丢。**最终归宿 = monge-ai 自己的 repo**(随产品代码走,联邦原则:项目细节进项目 repo、不进全局)。等 monge-ai repo 就位,把本目录整体挪过去。

## 内容
- `roles/mongolist.md` — 传统蒙文(Hudum)编码/整形/转写专家(Unicode 整形 · FVS/MVS · Menksoft 互操作);原是全局 `tier: core`,实为纯 monge-ai 领域角色。
- `eval/mongolist.py` — mongolist 的执行核验 validator。
- `eval/mongolian-shaping-fixtures.csv` + `fixtures-README.md` — 蒙文整形黄金集(占位,待真实案例填充)。

## 怎么用回来(在 monge-ai 项目里)
monge-ai 工作区里把 mongolist 作为**项目级角色**接回:或在 monge-ai repo 的 `.claude/agents/` 放 subagent,或(若仍走 OC 中央 roster)给它打 `project: monge-ai` 标签。全局通用角色(frontend/designer/data/content-writer 等)的蒙文/老年/竖排约束也已从全局剥除——monge-ai 需要时以**项目层 overlay**(项目 AGENTS.md / 项目级角色)承载,别再焊回全局。
