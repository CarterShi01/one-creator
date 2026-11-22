# 整理团队：让成员和能力清楚、不重复

改动都以草案提出，用户在 OC 里批准后才生效。OC 的工具不能删除成员或能力，需要删除的只列出建议。

1. 用 `team/ops/inspect/list-roster` 读全部成员，对需要细看的用 `team/ops/inspect/get-role` 读它的说明和能力；
   用 `team/ops/inspect/list-resources` 看团队里的能力和工具；用 `team/ops/govern/list-drafts` 看还在等决定的草案。
2. 找出这几类问题：
   - 两个成员职责重叠，或者同一项能力写在几个成员名下又各说各的；
   - 说明写不清楚：看不出负责什么、什么时候该找它；
   - 能力的说明过时，或和成员的职责对不上；
   - 已经没人用、或指向不存在的东西的成员和能力。
3. 给用户一份整理方案，每一项说明：是哪个成员或能力、有什么问题、打算怎么改。只改需要改的，不为整齐而重写。
   拿不准的列为「请你决定」；要删除的只写建议。
4. 用户同意后，每一项改动提交一份草案，用 `team/ops/govern/create-draft`。正文是一份 YAML，格式必须是：
   - 改成员的说明：`schema: oc.team-graph-draft/1`、`op: update_profile`、`profile`（成员名）、`description`、`instructions`（改后的全文）；
   - 改一项能力：`schema: oc.team-graph-draft/1`、`op: update_skill`、`profile`、`skill`（已有能力名）、`description`、`instructions`（改后的全文）。
   不要加别的字段。`name` 填成员名或能力名，`target_scope` 填 `role`（改成员）或 `resource`（改能力），
   `kind` 填 `role` 或 `skill`，`title`、`reason`、`effect` 用普通中文写清楚。OC 退回时按它给出的原因改正后再提交。
5. 告诉用户提交了几份草案，在 OC 的「团队」页面右侧「待决定」里逐份决定；还列出建议用户自己处理的删除项。
