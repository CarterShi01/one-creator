---
name: finding-unknowns
description: 开工前/进不熟领域时,按情境查该用哪句"抽未知"prompt——把没说出口的约束(unknown knowns)和没意识到的盲区(unknown unknowns)在动手前抽出来,省的是整轮返工。这是参照型速查表,不是流程:谁在什么时候用、用不用,完全自主,不产生任何等待点。来源:Anthropic《A Field Guide to Claude Fable — Finding Your Unknowns》(Thariq Shihipar, 2026-07),按 OC 双门结构裁剪(interview 与 deviations 已进 /work,不在此重复)。
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [methodology, planning, unknowns, clarification, prompting]
---

# finding-unknowns — 抽未知速查卡

核心论点一句话:**协作质量的瓶颈不在模型,在你能不能把自己的"未知"澄清出来**——prompt 是地图,现实是领土,差距里的每个空白都由手替你猜,猜错就返工。

四象限(拉姆斯菲尔德):
- **Known knowns** = 已写进 prompt/卡里的 → 不用管
- **Known unknowns** = 知道自己没想清 → 已由 `/work plan` 拆卡前 2-4 问覆盖
- **Unknown knowns** = 见了才认得、说不出来 → 用下表"原型/参照物"
- **Unknown unknowns** = 根本没意识到的盲区 → 用下表"blind spot pass"

## 情境 → prompt(临场取用,原样说就行)

| 情境 | 一句话 prompt |
|---|---|
| 进不熟的领域 / 新 vendor / 陌生子系统 | "我要动 X 但对这块一无所知,先帮我做个 **blind spot pass**,找出我相关的 unknown unknowns" |
| 方向没想清、见了才认得(UI/文案/API 形状) | "给我 **4 个截然不同的方向**(HTML 页/草稿),让我对着反应" |
| 有现成实现可参照 | 直接指:"**读 `<路径/repo>`,在 Y 里复刻同样的语义**"(参照物胜过千字描述) |
| 写大改动的 plan | "写实施计划,**把我最可能改主意的决策放最前**:数据模型、新接口、一切用户可见的" |
| 要拿 buy-in / 给未来的自己留档 | "把原型+spec+notes **打包成一页说明**,能直接扔给人看的那种" |

## 边界(别越用)

- **不是流程**:别把任何一行写成必经步骤——用的那次才付成本。
- 执行中偏离计划的记录走 `/work` 的 `Deviations:` 约定(骑 `work_report kind='discovery'`),不归这里。
- 合并前验收走 F13 ack 证据闸,不需要 quiz。
