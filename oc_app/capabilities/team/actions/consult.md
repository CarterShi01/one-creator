# 问问团队：这件事适合由谁来做

这个动作只读，不改任何东西，也不建任务。

1. 问清楚用户要做的是什么事。
2. 用 `team/ops/inspect/list-roster` 看团队里有哪些角色；范围明确时用 `team/ops/inspect/scope-roster` 缩小。
3. 对最相关的两三个角色，用 `team/ops/inspect/get-role` 看它会什么，
   用 `team/ops/inspect/list-resources` 和 `team/ops/inspect/list-hands` 看它用得上什么。
4. 告诉用户：最合适的是谁、为什么；有没有需要搭配的角色；团队现在缺什么。
   没有合适的角色就直说，不要硬配一个。
5. 用户想把这件事落成任务时，告诉用户可以用 `work/plan`。
