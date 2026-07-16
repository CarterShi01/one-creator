**CC:** 注意到 git log 里已有 `cdd9047 Add skill: algorithm-practice-headless-cost-note`，这个 skill 可能已落盘过。先查一下再决定是写入还是更新。

`tool: ToolSearch` args≈{"query": "select:mcp__brain-mcp__learn_deposit,mcp__brain-mcp__team_resources", "max_results": 2}

**CC:** 先查项目资源确认是否已存在，同时找一下已有 skill 文件。

`tool: mcp__brain-mcp__team_resources` args≈{"project": "algorithm_practice"}

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/algorithm_practice -path \"*/skills*\" -name \"*headless*\" 2>/dev/null; find /home/claude-user -path \"*/team*\" -name \"*headless*\" 2>/dev/null | head 

**CC:** skill 候选里没有这个条目，但有个提交 `cdd9047` 声称已加过。先找到当时写的文件，再看是否需要补到资源中心。

`tool: Bash` args≈{"command": "git -C /home/claude-user/workspace/algorithm_practice show --name-only cdd9047 2>&1 | head -30", "description": "Show files changed in the skill commit"}

`tool: Bash` args≈{"command": "cat /home/claude-user/workspace/algorithm_practice/SKILL.md 2>/dev/null || echo \"FILE_NOT_FOUND\"", "description": "Read the existing SKILL.md"}

**CC:** SKILL.md 本体完整，frontmatter 也符合要求。但 `team_resources` 里没出现它——说明还没注册进 `resources.yaml`（单一真相源）。找到它再补入。

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/one-creator* /home/claude-user/oc-wt-learn -name \"resources.yaml\" 2>/dev/null | head -5", "description": "Find resources.yaml location"}

`tool: Bash` args≈{"command": "grep -n \"algorithm-practice\\|algorithm_practice\\|headless-cost\" /home/claude-user/workspace/one-creator/team/core/resources.yaml | head -20", "description": "Check if skill already re

**CC:** 未注册。看一下 resources.yaml 的格式，找个已有 skill 条目参照。

`tool: Bash` args≈{"command": "grep -n \"kind: skill\" /home/claude-user/workspace/one-creator/team/core/resources.yaml | head -5", "description": "Find skill entries in resources.yaml"}

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/one-creator/team/core/resources.yaml", "limit": 60}

**CC:** 格式清楚了。找一下文件末尾，把新 skill 追加进去。

`tool: Bash` args≈{"command": "wc -l /home/claude-user/workspace/one-creator/team/core/resources.yaml && tail -20 /home/claude-user/workspace/one-creator/team/core/resources.yaml", "description": "Check resources.yaml 

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/one-creator/team/core/resources.yaml", "offset": 880, "limit": 10}

`tool: Edit` args≈{"replace_all": false, "file_path": "/home/claude-user/workspace/one-creator/team/core/resources.yaml", "old_string": "- name: equip-gap\n  labels: {kind: hook, hand: '*', project: '*', tier: 0}\n  de

**CC:** 验证注册成功。

`tool: Bash` args≈{"command": "grep -A5 \"algorithm-practice-headless-cost-note\" /home/claude-user/workspace/one-creator/team/core/resources.yaml", "description": "Verify skill entry in resources.yaml"}

**CC:** 落盘完成。

**做了什么：**
- SKILL.md 本体早已存在（`cdd9047` 提交，内容完整）
- 缺的是 `resources.yaml` 里的注册条目——现已补入，project=`algorithm_practice`，division=`engineering`

下次 `team_resources` 查 `algorithm_practice` 项目时，`algorithm-practice-headless-cost-note` 就会出现在候选列表里。