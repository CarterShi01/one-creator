# 领这个任务：领下用户点名的任务来做

用户点名的就是这一个任务，不要换成别的。

1. 用 `work/get-task` 读任务：要做什么、怎样算完成、属于哪个项目。再用 `work/task-lease` 看有没有别的 Agent 正在做；
   已经有人在做就告诉用户，不要抢。任务还有没完成的前置任务时，告诉用户它现在还不能开始。
2. 如果你还没在 OC 登记过自己，打开 `work/claim`，用其中的 `register-agent` 登记你是哪一种 Agent、在哪台机器上。
3. 告诉用户你打算怎么做这个任务。用户同意后，用 `work/claim/claim-task` 领它：`task_id` 填这个任务，
   `agent` 填你的种类（例如 claude、codex）。领不到时把 OC 给的原因告诉用户。
4. 做的时候按任务返回的说明办：在它指定的执行角色里工作，按时用 `work/claim/report-progress` 汇报一句进展，
   听从每次返回的 `control`；拿不准就用 `work/claim/ask-human` 问人，不要猜。租约凭证不要给任何人看。
5. 结果和验收材料按说明发布后，先给用户过目，再用 `work/claim/submit-task` 提交。做不下去就用
   `work/claim/release-task` 还回去，说明卡在哪里。
6. 最后告诉用户：结果在哪里、还有什么没做完。
