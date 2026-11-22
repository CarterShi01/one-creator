# 招新成员：按用户说的需要，提一个新成员的草案

这个动作只产生一份草案。新成员会以「培养中」出现在团队列表里，用户在 OC 里批准后才成为正式成员。

1. 问清楚用户缺的是什么样的成员：要它做哪类事、在什么情况下找它、做到什么程度算好、由哪种 Agent 来做。
2. 用 `team/ops/inspect/list-roster` 看团队现有成员；用 `team/ops/inspect/scope-roster` 缩小范围，
   对最相近的两三个用 `team/ops/inspect/get-role` 看它会什么。用 `team/ops/govern/list-drafts` 看是否已有类似的草案。
3. 已经有相近的成员时先告诉用户：也许给它加一项能力就够了（那用 `team/capture`），问用户还要不要新招。
   已有类似草案时告诉用户去决定那一份，不重复提。
4. 用 `team/ops/inspect/list-hands` 看有哪些可以运行成员的 Agent 种类，`hand` 只能从里面选。
   需要现成的技能或工具时，用 `team/ops/inspect/list-resources` 查团队里已有的，写进说明里，不要编造。
5. 写草案正文。正文必须是下面这种格式的一份 YAML，否则 OC 不接收：

   ```yaml
   schema: oc.team-graph-draft/1
   op: add_profile
   profile: market-analyst       # 新成员名：小写字母、数字和连字符，不能和现有成员重名
   hand: claude-code             # 由哪种 Agent 来做，用 list-hands 里的名字
   description: 做市场和竞品分析，给出有出处的结论
   instructions: |
     职责：……
     什么时候找它：……
     怎么做：
     1. ……
     2. ……
     不做什么：……
   ```

   可选 `project`（只服务某个项目时写项目的 slug）。不要加这里没有列出的字段。
6. 把草案完整列给用户：成员名、由谁来做、职责、什么时候用、正文、为什么需要它。
7. 用户同意后，用 `team/ops/govern/create-draft` 提交：`body` 填第 5 步的 YAML，`name` 填新成员名，
   `target_scope` 填 `role`，`kind` 填 `role`，`title`、`reason`、`effect` 用普通中文写清楚。
   OC 退回时按它给出的原因改正后再提交。
8. 告诉用户：新成员以「培养中」出现在 OC 的「团队」列表里，在右侧「待决定」里批准后成为正式成员；批准前团队不会有任何变化。
