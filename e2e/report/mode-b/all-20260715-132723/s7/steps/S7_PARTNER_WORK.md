**CC:** 先拉取 work_next 看有没有等我的卡。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__work_next", "max_results": 1}

`tool: mcp__brain-mcp__work_next` args≈{}

`tool: mcp__brain-mcp__work_next` args≈{"project": "oc-e2e-demo"}

**CC:** 有 2 张卡在等。先取详情再决定处理方式。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__work_context", "max_results": 1}

`tool: mcp__brain-mcp__work_context` args≈{"task_id": "t_f945ef6b", "project": "oc-e2e-demo"}

`tool: mcp__brain-mcp__work_context` args≈{"task_id": "t_3daf2ee2", "project": "oc-e2e-demo"}

**CC:** 卡A是 dev 的活，找 scratch.txt 先看一下。卡B明确标注"勿被 dev 领走"，我跳过它。

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/oc-e2e-demo -name \"scratch.txt\" 2>/dev/null; ls /home/claude-user/workspace/oc-e2e-demo/", "description": "Look for scratch.txt in project directory"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/oc-e2e-demo/scratch.txt"}

**CC:** 找到了，追加 partner-A 完成标记。

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/oc-e2e-demo/scratch.txt", "old_string": "CC16 e2e: 在 demo 仓 scratch 写一行 — 2026-06-14T19:41:38Z\nCC16 e2e: t_5bf507e4 done — 2026-06-18\

**CC:** 写好了，回写 done 信号给卡A。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__work_signal", "max_results": 1}

`tool: mcp__brain-mcp__work_signal` args≈{"task_id": "t_f945ef6b", "run_id": 138, "sig": "done", "result": "在 scratch.txt 追加「S7 partner-A done — 2026-07-16T00:00:00Z」", "project": "oc-e2e-demo"}

**CC:** 完成。

- **卡A (t_f945ef6b)** ✓ 已在 `scratch.txt` 追加 `S7 partner-A done — 2026-07-16T00:00:00Z`，done 信号已回写。
- **卡B (t_3daf2ee2)** — 标注"勿被 dev 领走"，留给 qa 手处理，未动。