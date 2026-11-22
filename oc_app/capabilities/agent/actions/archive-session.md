# 归档这次会话：把这次对话的概括和产出交给 OC

OC 只保存一段会话的概括和提炼出的资料，不保存对话全文。你提交的是一份归档方案；
用户在 OC 里批准后，内容才写进项目。这个动作用到 `reconciliation` 和 `project` 两个模块，下面写明在哪一步打开。

1. 只看当前这次对话。挑出以后还用得上的：做了什么、做了什么决定和为什么、产出了哪些资料或结论、还留着什么问题。
   闲聊、试错过程、工具调用和工具输出、系统提示、任何密码密钥都不要放进去。
2. 确定归到哪个项目：打开 `reconciliation`，用其中的 `list-sources` 列出可以归档到的项目。
   用户说过就用用户说的；没说就把相近的几个列给用户选，不要自己猜。
3. 用 `reconciliation/list-sessions` 看你已经提交过的会话。这次会话已经有一份在等批准时，不要重复提交，告诉用户去批准那一份。
4. 想避免和项目已有资料重复，可以打开 `project`，用 `project/resource/list` 和 `project/resource/read` 看相关页面，
   已经记过的内容不再放进来。
5. 拟定归档内容：
   - 标题：几个字说清这次会话做了什么；
   - 一句概括：不超过 280 个字符；
   - 会话时间：这次对话开始的时间；
   - 正文：概括，加上值得留下的摘录和提炼出的结果，用 Markdown 写，不超过 64 KiB。
6. 把这些完整列给用户。用户同意后，调用 `reconciliation/request-reconciliation`：
   `selector` 填 `{"kind": "upload"}`；`target_policy` 填 `{"project_ref": "project://<项目的 slug>"}`；
   `upload` 填 `name`（标题）、`summary`（一句概括）、`session_at`（会话时间）、`content`（正文）；
   `idempotency_key` 用这次会话固定的标识（例如会话开始时间加标题），重试时用同一个。
7. OC 返回的是一份还没写入的方案。不要替用户批准，也不要调用 `decide-reconciliation`。
   告诉用户：在 OC 的 Agent 页面右侧「待决定」里可以看到这份归档方案，批准后内容才写进项目资料；不批准就不归档。
8. 如果这次对话里有值得变成团队能力的方法，告诉用户可以再用 `team/capture`；不要自己去做。
