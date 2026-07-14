`tool: Bash` args≈{"command": "cat /home/claude-user/.claude/projects/-home-claude-user-workspace-algorithm-practice/memory/MEMORY.md 2>/dev/null; echo \"---\"; ls /home/claude-user/.claude/projects/-home-claude-user-w

`tool: Write` args≈{"file_path": "/home/claude-user/.claude/projects/-home-claude-user-workspace-algorithm-practice/memory/feedback_headless_batch_cost_estimate.md", "content": "---\nname: feedback-headless-batch-cost-e

`tool: Write` args≈{"file_path": "/home/claude-user/.claude/projects/-home-claude-user-workspace-algorithm-practice/memory/MEMORY.md", "content": "- [Headless batch cost estimate](feedback_headless_batch_cost_estimate.m

**CC:** 已记为一条 feedback 记忆(跨项目通用规则,不是这个 C++ 仓库特有的,所以没走 OC 的 `learn_deposit`,而是存进了我的持久 memory):

> headless 批量跑 `claude -p` 之前,先粗估一下 token/成本规模,别直接跑;规模大时这本身也可能碰"花钱"硬门,值得先亮出来。

之后任何会话里我要建议或帮你搭批量 `claude -p` 脚本,都会先带上成本估算这一步。