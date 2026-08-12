**CC:** 收到,按提议的默认值(project slug/title = `algorithm_practice`/"算法练习",area = `growth`)继续。先注册 Project,再落三张卡。

`tool: mcp__brain-mcp__project_upsert` args≈{"slug": "algorithm_practice", "title": "算法练习", "area": "growth", "category": "lab", "description": "C++ 算法刷题练习仓库 —— 按数据结构分类(array/string/link 等)存放 LeetCode 题目实现,每题含多解法对比与 main() 里的简单测试断言,统一走 CMake 构建

`tool: mcp__brain-mcp__team_commit` args≈{"goal": "新增两道算法题(array/two_sum, string/reverse_words)并更新 README 题目索引", "planner_ref": "agent://cc-sonnet", "root_assignee": "dev", "project": "algorithm_practice", "subtasks": [{"title": "array/two_s

**CC:** 三张卡已落好,都挂在 `algorithm_practice` 项目下(WorkItem `workitem://algorithm_practice/wi_f2c1df9511495555b954ddb5e8d12bdc`),assignee 都是 dev:

- **TASK-2** — array/two_sum 实现(ready,可领)
- **TASK-3** — string/reverse_words 实现(ready,可领)
- **TASK-4** — 更新 README 索引(依赖 TASK-2、TASK-3,先 todo,②③完成后自动变 ready)

board: `algorithm_practice/wi_f2c1df9511495555b954ddb5e8d12bdc-array-two-sum-string-reverse-words-readme`

注意:系统提示这件 WorkItem 的 `success_criteria` 目前是占位值,验收时无判据可依 —— 建议之后用 `workitem_update` 补一下真正的验收标准。另外这三张卡都标为"需要人亲自干"(非自治),要用 `/work` 去领取执行。