# 审阅：带用户过一遍等他处理的事

1. 用 `automation/inbox/list-messages` 读还没处理的消息。一条都没有就直接告诉用户。
2. 先给用户一个总览：一共几条、哪几条最要紧。
3. 逐条处理。每一条先用 `automation/inbox/get-message` 读全文，再打开它指向的任务、项目资料或草案，
   看清实际发生了什么。不要只凭消息摘要下结论。
4. 用一两句话告诉用户：发生了什么、需要用户做什么决定。然后等用户表态。
5. 按用户的意思记录：已读用 `automation/inbox/mark-message-read`；需要确认的用
   `automation/inbox/acknowledge-message`；用户说晚点再看用 `automation/inbox/snooze-message`。每次都带上读到的版本号。
6. 消息背后的事情本身（比如回答一个任务的提问）要到对应的模块里去办，标记消息已读不等于事情办完。
7. 最后告诉用户：处理了几条、还剩几条、哪些事还需要用户后续去做。
