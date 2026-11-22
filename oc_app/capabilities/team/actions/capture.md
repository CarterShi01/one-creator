# 沉淀能力：把证明有用的方法变成团队能力的草案

这个动作只产生一份草案。草案不会直接改动团队，要由用户在 OC 里决定是否采纳；用户批准后，改动才生效。

1. 和用户确认要沉淀的是哪个方法：它解决什么问题、在什么情况下用、步骤是什么。
   只在这一次碰巧有用、换个场合不成立的方法，建议用户不要沉淀。
2. 用 `team/ops/inspect/list-roster` 和 `team/ops/inspect/list-resources` 看团队是否已经有相同或相近的能力；
   用 `team/ops/govern/list-drafts` 看是否已有类似的草案。已经有的就告诉用户，不重复提。
3. 决定草案做哪一种改动，优先前两种：
   - `add_skill`：给已有成员加一项能力；
   - `update_skill`：改写已有成员的一项能力；
   - `add_profile`：新增一个成员（它会以「培养中」出现在团队列表里，批准后成为正式成员）。
4. 写草案正文。正文必须是下面这种格式的一份 YAML，否则 OC 不接收：

   ```yaml
   schema: oc.team-graph-draft/1
   op: add_skill
   profile: dev                 # 成员名，用 list-roster 里的名字
   skill: review-diff           # 新能力的名字：小写字母、数字和连字符
   description: 合并前审一遍改动，找出风险和漏测
   instructions: |
     在什么情况下用：……
     怎么做：
     1. ……
     2. ……
     为什么这样做：……
     出处：这次会话里证明有效的做法。
   ```

   - `update_skill` 的字段和 `add_skill` 相同，`skill` 写已有能力的名字，`description`、`instructions` 写改后的全文；
   - `add_profile` 不写 `skill`，写 `profile`（新成员名）、`hand`（由哪种 Agent 来做，如 `claude-code`、`codex`）、
     `description`、`instructions`，可选 `project`；
   - 不要加这里没有列出的字段。
5. 把草案完整列给用户：改动的种类、成员、名称、正文、理由、预期效果。
6. 用户同意后，用 `team/ops/govern/create-draft` 提交：`body` 填第 4 步的 YAML，`name` 填能力名或新成员名，
   `target_scope` 填 `resource`（加能力、改能力）或 `role`（新成员），`kind` 填 `skill` 或 `role`，
   `title`、`reason`、`effect` 用普通中文写清楚。OC 退回时按它给出的原因改正后再提交。
7. 告诉用户草案已提交，在 OC 的「团队」页面右侧「待决定」里可以查看并决定；批准前团队不会有任何变化。
