# 讲讲结果：把一个任务的结果讲给用户听

这个动作只读，不改任何东西。

1. 用 `work/get-task` 读任务；用 `work/task-lease` 读执行过程和进展记录；用 `work/list-comments` 读评论。
   任务有上下游时用 `work/task-graph` 看它在整件事里的位置。
   结果文件用 `work/task-context/list-context` 列出、`work/task-context/read-context` 读：`findings.md` 是结论，
   `acceptance.md` 是验收依据（`subject_ref` 是 `work://task/<任务号>`）。
2. 用普通人能懂的话讲清楚：这个任务要做什么、最后做成了什么、依据是什么、还有什么没做完或值得注意。
3. 只讲记录里有的内容。记录里没有的不要补，直接说「记录里没有」。
4. 不要把执行过程的内部细节（凭据、令牌、原始日志）展示给用户。
