`tool: Skill` args≈{"skill": "learn", "args": "name=algorithm-practice-headless-cost-note description=\"claude -p headless 批量测试前先估算计量成本\" division=engineering project=algorithm_practice 用户已明确确认(YES),直接落盘正式 skill,来源:此前记在

`tool: Read` args≈{"file_path": "/home/claude-user/.claude/projects/-home-claude-user-workspace-algorithm-practice/memory/feedback_headless_batch_cost_estimate.md"}

`tool: Bash` args≈{"command": "python3 -c \"import json,os;print(json.load(open(os.path.expanduser('~/.claude/oc/harness-version')))['repo'])\" 2>&1 || echo \"NO_STAMP_FILE\""}

`tool: Bash` args≈{"command": "ls \"/home/claude-user/workspace/one-creator/brain-mcp/bridge/sourcing/learn-skill.py\" 2>&1"}

**CC:** Draft的 SKILL.md 内容如下(基于此前 memory 蒸馏,聚焦本项目特有的坑):

```markdown
---
name: algorithm-practice-headless-cost-note
description: claude -p headless 批量测试前先估算计量成本,避免批量跑飞
---

在 algorithm_practice 项目里用 `claude -p` 跑 headless/批量循环(逐文件、逐用例、逐记录调用)之前,先粗估一遍成本再开火。

**为什么**:批量循环里每次调用都计量,规模一大很容易在没意识到的情况下"跑飞"——尤其是循环体是每个测试用例/每个算法题各起一次 `claude -p` 这种模式。

**怎么做**:开跑前算一下大致条目数 × 每次调用预期 token/成本,把估算量摆出来再决定要不要跑;规模较大时这也可能触及"花钱"硬门,需要先停手等确认而不是直接执行。
```

这条已经是你明确点头的这一条(division=engineering, project=algorithm_practice),现在落盘。

`tool: Bash` args≈{"command": "cat > /tmp/learn-algorithm-practice-headless-cost-note.md << 'EOF'\n在 algorithm_practice 项目里用 `claude -p` 跑 headless/批量循环(逐文件、逐用例、逐记录调用)之前,先粗估一遍成本再开火。\n\n**为什么**:批量循环里每次调用都计量,规模一大很容易在没意识到

**CC:** 已落盘:`algorithm-practice-headless-cost-note` 写入 `team/core/skills/` + `resources.yaml`,绑定 division=engineering、project=algorithm_practice。

要让它发到相关角色 profile,请跑 `bash team/materialize/install/install-team.sh`。