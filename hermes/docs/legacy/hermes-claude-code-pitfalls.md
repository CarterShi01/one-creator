---
doc: reference
title: "Claude Code — Hermes 环境特殊坑点"
status: external-package
summary: "Hermes 环境特殊坑点"
last_reconciled: "2026-07-03"
---

# Claude Code — Hermes 环境特殊坑点

## ⛔ `--dangerously-skip-permissions` 被 Hermes 安全策略拦截

**现象：** 在 Hermes session 里用 `terminal(command="claude -p --dangerously-skip-permissions ...")` 调用时，命令会被静默终止（`exit_code: -1`，无输出）。

**原因：** Hermes 安全策略默认拦截含此 flag 的命令，防止无提示的破坏性操作。

**解法：** 改用 `--allowedTools` 精确授权，例如：
```bash
claude -p "任务描述" --allowedTools "Read,Edit,Bash" --max-turns 10
```
这样 Claude Code 在 print mode 下仍能正常运行，不会被拦截。

**注意：** 此限制在 Hermes-managed terminal 里存在；从普通 shell（非 Hermes）直接运行 `claude --dangerously-skip-permissions` 是正常的。

---

## 混合交互模式（Claude Code 分析 + Hermes clarify 点选）

**场景：** 用户需要看到多个方案并点选，而 Claude Code 只返回文本。

**模式：**
1. 用 `claude -p` 让 Claude Code 做分析，输出方案列表（JSON 或文本）
2. 用 Hermes 的 `clarify` 工具，把方案转为点选卡，让用户点击
3. 根据用户选择，再调 `claude -p` 执行对应方案

**示例：**
```python
# Step 1: Claude Code 分析，输出方案
terminal(command='claude -p "分析 /workspace/demo/app.py，给出 3 种输入校验方案，列出优缺点" --allowedTools "Read" --max-turns 5', timeout=60)

# Step 2: Hermes 用 clarify 让用户点选
clarify(question="选哪种方案？", choices=["方案 A — raise TypeError", "方案 B — 类型注解", "方案 C — 装饰器"])

# Step 3: 根据用户选择，调 Claude Code 执行
terminal(command=f'claude -p "用方案 {user_choice} 修改 add()" --allowedTools "Read,Edit" --max-turns 8', timeout=120)
```
