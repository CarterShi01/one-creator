# 盘点缺什么：看看团队还缺哪些成员和能力

这个动作只读，不改任何东西，也不提交草案。

1. 用 `team/ops/inspect/list-roster` 读全部成员，用 `team/ops/inspect/list-resources` 看团队已有的能力，
   用 `team/ops/inspect/list-hands` 看能运行成员的 Agent 种类；需要时用 `team/ops/inspect/get-role` 细看某个成员。
2. 看用户实际在做什么：打开 `project` 模块，用其中的 `list-projects` 看用户的项目；再打开 `work` 模块，
   用其中的 `list-tasks` 看任务，特别是没有分配成员、或标明缺少某种能力的任务。用户点名了范围就只看那一部分。
3. 对照两边，找出：
   - 经常要做、却没有成员负责的事；
   - 有成员负责、但缺少关键能力的；
   - 只有一种 Agent 能做、换个 Agent 就没人做的。
   每一条都要能指回具体的项目或任务；指不回去的不要写。
4. 告诉用户缺什么、为什么这么判断、先补哪个最值。没有明显缺口就直说。
5. 用户想补的时候，告诉用户：缺成员用 `team/hire`，缺能力用 `team/capture`；不要自己去做。
