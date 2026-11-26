---
id: "0174"
title: "动作带是三排分组带；动作是否适用由目录声明；一台 OC 只有一个对外地址"
status: accepted
date: 2026-11-25
decision: "资源页（Agent、项目、团队、工作）的功能区从一行改成 108px 高的三排分组带：最左是范围标识，New / Use / Organize / Review 四组，每个动作是图标加名称，大动作占满三排、小动作三个一列，一个交给 Agent 的动作可以登记多种做法（拆分按钮 + 做法菜单），组放不下时出现组内「更多」，再窄时按固定顺序收窄，带子高度不变、不横向滚动。动作目录每行增加 icon、prominent、variants、requires、danger 五个可选字段；requires 引用前端合同 ACTION_CONDITIONS 里的条件名，页面只报告选中对象的事实，不再自己决定藏哪个按钮；交给 Agent 的动作只会因不适用而隐藏，从不变灰。/v1/server-info 的 public_origin 与 Agent 接入合同的 oc_origin 由同一个函数给出：OC_PRIVATE_PUBLIC_ORIGIN、OC_APP_PUBLIC_URL、请求本身的地址依次取用，非本机主机一律按 HTTPS；接入合同拒绝发布的地址在 422 的 detail 里写明。资源页首屏改为排序卡片墙（工作仍是看板），详情改为「左侧可搜索树 + 右侧详情」，左上是返回所属集合的箭头。"
why: "所有者 2026-11-25 认为动作和它的两个作用域是这个软件的灵魂，要像 Word 的「开始」选项卡那样分组、加高、可以有下拉做法。一行带子在 50 个动作时就要折叠，看不出这个软件会做什么。原合同「页面从不自行增减按钮，从不置灰」让 active 的项目同时显示暂停和继续；把条件交给每个页面又会回到各页各写一套。Agent 接入页读不到地址的已查明原因之一：代理没传协议头时，接入合同按请求拼出 http://<公网主机>，合同本身拒绝这样的地址，而 server-info 又按另一套顺序读环境变量。"
deciders: [founder, architect]
tags: [frontend, design, actions, ribbon, agent-setup]
project: "one-creator"
depends_on: ["0158", "0167", "0170"]
related_to: ["0168"]
design_refs: ["30-interfaces/cockpit", "10-application/capabilities", "30-interfaces/http"]
supersedes: null
superseded_by: null
---

# 0174. 动作带是三排分组带；动作是否适用由目录声明；一台 OC 只有一个对外地址

设计：[`docs/work/wi_20261125-resource-experience-unification/context/spec.md`](../work/wi_20261125-resource-experience-unification/context/spec.md)；
设计稿：预览分支 `preview/resource-experience`；交接：[`docs/briefs/resource-experience-handoff.md`](../briefs/resource-experience-handoff.md)。

## 决策

1. **动作带**（`frontend/workspace/src/surfaces/resource/ribbon.tsx`）：三排、108px、两态同高。宽度不够时的让步顺序由
   `query/views/ribbon-layout.ts` 的 `planRibbon` 按量好的宽度一次算出（筛选收成按钮 → 组内收进「更多」→ 大变小 →
   直接操作只留图标 → Review、Organize 整组收起 → Agent 动作只留图标 → Use、New 收起）。
2. **目录字段**（`oc_app/capabilities/actions.py`）：`icon`、`prominent`、`variants`（第一种做法就是默认，与按钮复制同一句话）、
   `requires`、`danger`（只用于直接执行的操作）。旧客户端忽略这些字段，旧服务端不返回时新客户端按默认值处理。
3. **条件词汇表**在 `frontend/contract/actions.ts` 的 `ACTION_CONDITIONS`，分「适用」与「前提」两类；`check_actions` 读这张表，
   目录只能引用表里的名字，交给 Agent 的动作只能用「适用」类。客户端不认识的条件按成立处理，服务端在执行时裁决。
4. **一个对外地址**（`oc_app/http_api/public_origin.py`）：server-info 与 `/v1/distribution/setup`、`/api/setup`、`/setup`
   都用 `instance_origin`。两个环境变量都配置且不相等时启动日志警告一次。
5. **页面模板**：首屏卡片墙按「等你处理的在前，其余按最近使用、再按最近活动」排序；「最近使用」来自 Contexture 的使用账本（框架 ADR 026），数据不出实例、可关闭，关闭时只用已有事实；一次浏览中冻结顺序；
   每批 24 张、显式加载更多；离开去详情再回来，恢复批次、滚动和焦点卡片（存在按 OC 地址与账号隔离的界面状态里）。

## 后果

- 新增一个动作 = 在所属模块的 `actions.py` 加一条声明，带上图标（`ActionIcon` 里有的名字）与条件；页面不用改。
- 新增一个条件 = 在 `ACTION_CONDITIONS` 加一行，并让对应页面在 `query/views/resource-facts.ts` 报告它。
- 新增一种做法 = 先在动作的 procedure 里写明这种做法怎么做，再登记 `variants`；只改菜单不改 procedure 的做法不被接受。
- 设计文档里「没有的动作不显示、不变灰」「功能区一行」的说法作废，以本记录和设计文档的现行描述为准。
- 2026-11-26：页面部分（范围标识、Agent 卡片墙、工作的两个视图、颜色分配）由 [0175](0175-resource-pages-paper-frame-region-bars-task-graph-is-a-detail-state.md) 修订；本记录的动作带、目录字段、条件与对外地址仍然有效。
