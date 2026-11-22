# 去领任务：到 OC 领一个任务来做

用户说这句话，就是同意你去领一个任务。领到之后、动手之前，仍要先让用户知道你要做什么。

1. 如果你还没在 OC 登记过自己，打开 `work/claim`，用其中的 `register-agent` 登记你是哪一种 Agent、在哪台机器上。
2. 用 `work/claim/next-task` 领 OC 分给你的下一个任务，`agent` 填你的种类（例如 claude、codex）；
   用户点名了项目就带上 `project`，只在那个项目里领。
3. 没有领到时，它会说明原因和什么时候再来；把原因告诉用户。这时可以用 `work/ready-tasks` 列出现在就能开始的任务，
   用户点名其中一个时，改用 `work/claim/claim-task` 领那一个。
4. 领到后用 `work/get-task` 读任务，告诉用户：是哪个任务、要做成什么、怎样算完成、你打算怎么做。
   用户同意后再开始；用户不想做这个就用 `work/claim/release-task` 把它还回去，写明原因。
5. 做的时候按任务返回的说明办：在它指定的执行角色里工作，按时用 `work/claim/report-progress` 汇报一句进展，
   听从每次返回的 `control`（继续、暂停、等待、停止）；拿不准就用 `work/claim/ask-human` 问人，不要猜。
   领到的租约凭证不要给任何人看。
6. 结果和验收材料按说明发布后，先给用户过目，再用 `work/claim/submit-task` 提交。做不下去就用
   `work/claim/release-task` 还回去，说明卡在哪里。
7. 最后告诉用户：做了哪个任务、结果在哪里、还有什么没做完。
