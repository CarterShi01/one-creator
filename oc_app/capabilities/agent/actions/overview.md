# 看看全部 Agent：现在有哪些 Agent 连着 OC

这个动作只读，不改任何东西。

1. 打开 `work` 模块，用其中的 `dispatch-status` 看有哪些 Agent 登记过、各自是否联系得上、手上有没有正在做的任务。
2. 打开 `resident` 模块：`providers` 下的 `list` 看有哪些长期运行的 Agent；`automations/definitions` 下的 `list`
   看各个 Agent 登记过的定时任务；`connections` 下的 `list` 看它们连着哪些外部服务。
3. 按 Agent 逐个告诉用户：它是谁、在哪台机器上、最近是否在线、正在做什么、有哪些定时任务。
4. 信息是 Agent 自己上报的，可能不是最新。看到很久没有更新的记录要说明「这是它上次上报的情况」。
5. 发现某个 Agent 从没盘点过，告诉用户可以在那个 Agent 里用 `agent/inventory`。
