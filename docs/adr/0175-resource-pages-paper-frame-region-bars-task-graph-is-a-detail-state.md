---
id: "0175"
title: "资源页是纸框里的一张亮纸；导航放在所属区域的横条里；依赖图是任务详情的第二种状态"
status: accepted
date: 2026-11-26
decision: "资源页的颜色改为：动作带与左侧导航同一种暖纸色，带下的树、正文、右侧栏都是与顶栏相同的亮色，只用细线分开；大动作是纸上的白键。动作带不再有「作用于」范围标识，作用对象就是当前选中的东西。左侧树与正文各有一条 40px 的区域横条：树的横条是「返回」加查找（Agent 页是「接入 Agent」），正文的横条写当前打开的是什么，并放只属于它的切换、搜索和集合的筛选；右侧栏没有横条，上下两块，改动记录在上，等你决定在下。页面不再有二级 tab：工作去掉「看板 | 依赖图」，依赖图是打开任务后的第二种状态。Agent 页没有卡片墙，直接打开排在最前的 Agent；接入 Agent 是一个弹窗。Windows 的窗口按钮带跟随当前页面顶栏的高度。"
why: "所有者 2026-11-26 看了上一轮的资源页统一后认为：功能区变成亮白、正文变成暖纸色不好看，以前「功能区暖纸、正文与顶栏一样亮」更好；「作用于 XXX」应该是隐藏的用户心智，不该写出来；一个人只有几个 Agent，独立的卡片墙没有必要；工作的两个 tab 是别扭的二级导航，真要二级导航应像自动化、主机那样放在左侧结构里，或放在它所属区域的横条里。四套配色方案中所有者选了「纸框」。"
deciders: [founder, architect]
tags: [frontend, design, resource-pages, navigation, work, agent, desktop]
project: "one-creator"
depends_on: ["0170", "0174"]
related_to: ["0172"]
design_refs: ["30-interfaces/cockpit"]
supersedes: null
superseded_by: null
---

# 0175. 资源页是纸框里的一张亮纸；导航放在所属区域的横条里；依赖图是任务详情的第二种状态

修订的是 0174 的页面部分（范围标识、卡片墙、工作的两个视图）；动作带的分组、目录字段、条件词汇表与对外地址不变。
交接：[`docs/briefs/resource-experience-handoff.md`](../briefs/resource-experience-handoff.md) 第七节；
设计稿与实现截图：预览分支 `preview/ribbon-colours`（`design/`、`implemented/`）。

## 决策

1. **颜色分配**（`frontend/workspace/src/surfaces/resource/resource.css`，只用现有颜色变量，四个配色主题都成立）：
   动作带 `canvas`、组间线 `line-strong`，与左侧导航连成一个工具框；树、正文、右侧栏 `instrument`；
   大动作的图标是 `instrument` 白键加一圈线；卡片是 `workspace` 纸色。动作带上的文字至少用 `steel`（纸色上 `muted` 不到 4.5:1）。
2. **没有范围标识**：动作带最左不再写「作用于 · 项目 / 名称」，`planRibbon` 也不再为它留宽度。
3. **区域横条**（`.oc-region-bar`，40px，亮色，下面一条线）：
   - 树：一行，`← 返回` 加查找。文字只写「返回」，无障碍名称仍说明回到哪里（「返回全部项目」「返回看板」）。
     没有集合可返回的模块（Agent）在这个位置放它唯一不属于某个对象的动作：`＋ 接入 Agent`。
   - 正文：`ResourcePage` 的 `bar` 写当前打开的是什么（任务 #305、项目 · 上级 / 名称、成员 · 来源、Agent · 所在电脑），
     以及只属于它的东西（任务的「详情 | 依赖图」、项目里的搜索）；集合页的筛选（`view`）从动作带移到这里。
   - 右侧栏不跟着对齐：两块，改动记录在上，一条线，等你决定在下，各自滚动。
4. **没有二级 tab**：工作只有看板一个首屏。依赖图是打开任务后的第二种状态，地址 `?v=work&work_view=dag&task=<id>`；
   树不动，在图里点一个节点就以同一状态打开那个任务。指向任务的链接（问题、会话、托管）打开详情 `?v=work&task=<id>`；
   旧的 `work_view=dag&task=<root>&sel=<id>` 打开 `sel` 那个任务的详情。
5. **Agent**：没有卡片墙，打开 Agent 就是树加排在最前的那个 Agent（有会话待归档的在前，其后在线、最近调用）；
   `agent_view=connect` 是盖在页面上的弹窗，关掉回到原来打开的对象。树里没有完成登记的 Agent 带 `data-registered="false"`。
6. **Windows 窗口按钮**（`frontend/client/host/lib/mac-chrome.cjs` 的 `titleBarOverlayHeight`）：按钮带高度等于当前页面顶栏高度减 1px
   （工作区 39、连接页 47），随导航更新；原来固定 48px，比 40px 的工作区顶栏低出 8px。

## 不做

- 右侧栏不做「等你决定 | 改动记录」切换，也不加横条。
- 依赖图不做浮窗：浮窗里点节点不能顺手打开它的详情。
- 动作带右端的「等你决定 / 改动记录」定位按钮保留，不在本次调整。

## 兼容

- 地址：`work_view=dag` 不带 `sel` 是依赖图状态，带 `sel` 是那个任务的详情；`agent_view=connect` 仍是接入入口。
- 测试用无障碍名称定位的「返回全部项目」「返回看板」不变；「工作视图」导航不再存在，依赖图切换的导航名是「任务的两种看法」。
