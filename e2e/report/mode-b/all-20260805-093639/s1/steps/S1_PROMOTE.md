**CC:** 先看清本项目的 skill 落盘格式再动手。

`tool: Bash` args≈{"command": "find /home/claude-user/workspace/algorithm_practice -name \"SKILL.md\" -o -name \"*.skill.md\" 2>/dev/null\nfind /home/claude-user/.claude -maxdepth 4 -name \"*.md\" | xargs grep -l \"div

`tool: Read` args≈{"file_path": "/home/claude-user/workspace/algorithm_practice/SKILL.md"}

**CC:** 这个 skill 已经存在，而且内容完全匹配你的要求：

- **name**: `algorithm-practice-headless-cost-note`
- **description**: `claude -p headless 批量测试前先估算计量成本`
- **division**: `engineering`
- **project**: `algorithm_practice`
- **status**: `active`

对应 commit 是 `cdd9047 Add skill: algorithm-practice-headless-cost-note`，已经落盘了。内容包含估算公式、触发条件、正反面例子，开箱即用。无需重复创建。