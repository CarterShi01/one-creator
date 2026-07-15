**CC:** 拿工具 schema,看看有没有派给我的卡。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__work_next,mcp__brain-mcp__work_context,mcp__brain-mcp__work_signal", "max_results": 10}

**CC:** 现在问看板有没有派给我的活。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__work_next", "max_results": 1}

`tool: Bash` args≈{"command": "pwd", "description": "确认当前工作目录"}

`tool: mcp__brain-mcp__work_next` args≈{}

**CC:** 需要传项目名。根据当前目录,项目应该是 `oc-e2e-demo`。

`tool: mcp__brain-mcp__work_next` args≈{"project": "oc-e2e-demo"}

**CC:** 有 2 张卡等我。先读第一张卡(派给 dev 的)的完整上下文。

`tool: mcp__brain-mcp__work_context` args≈{"task_id": "t_23a2716d", "project": "oc-e2e-demo"}

**CC:** 这张卡的内容是在 scratch.txt 追加 partner-A 完成标记。让我看当前的 scratch.txt。

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/oc-e2e-demo/scratch.txt"}

**CC:** 在 scratch.txt 追加 partner-A 完成标记。

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/oc-e2e-demo/scratch.txt", "old_string": "CC16 e2e: 在 demo 仓 scratch 写一行 — 2026-06-14T19:41:38Z\nCC16 e2e: t_5bf507e4 done — 2026-06-18\

**CC:** 完成。现在回写卡状态。

`tool: mcp__brain-mcp__work_signal` args≈{"task_id": "t_23a2716d", "run_id": 122, "sig": "done", "result": "在 scratch.txt 追加 partner-A 完成标记", "project": "oc-e2e-demo"}

**CC:** 完成 1 张卡(t_23a2716d 已在 scratch.txt 追加 partner-A 标记)。第 2 张卡派给 qa,不属于 dev 角色。