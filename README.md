# 统一资源页面：高保真示意图 第 3 版（仅供评审，实施对照）

与设计稿 `docs/briefs/data-action-outside-in-design.md` 一致，是第一轮前端实施的验收对照。
四个资源（Agent、项目、工作、团队）共用一个页面模板；自动化和连接流程不动。图中数据均为示例。

## 与第 2 版的区别

- 功能区只显示当前选中数据登记的动作，不再变灰；某个分组没有动作时整组不出现。
- 粒度只到集合和对象，去掉了「局部范围」那张图。
- 团队取消「招新与培养」页签，培养中的候选作为成员列表的一组，等你决定时进 Review。
- 工作看板沿用现有五列：待办、就绪、进行中、阻塞、已完成。
- 带青色圆点的命令是复制一句话给 Agent，不带的是直接执行（编辑、归档、改状态等手工操作也登记成动作）。

## 项目

![](01-project-list.png)
![](02-project-object.png)
![](03-project-hover.png)
![](04-project-copied.png)
![](05-project-receipt.png)

## 工作

![](06-work-list.png)
![](07-work-object.png)

## Agent

![](08-agent-list.png)
![](09-agent-connect.png)
![](10-agent-object.png)

## 团队

![](11-team-list.png)
![](12-team-object.png)
