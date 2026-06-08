# `cc/` — Claude Code(A 类·造物万能手·核心)
- **类型**:CLI(per-profile,`CLAUDE_CONFIG_DIR → profiles/<role>/claude-code`)
- **被哪个 role 用**:**所有 worker**(每 profile 各驱自己的 CC)
- **场景举例**:dev 写代码 · qa 跑测试 · content-writer 起草 · 做 PPT/分析(A 类全委托)。
- **隔离/身份**:per-profile 配置隔离,凭证**共享一份 Max OAuth**(softlink)。
- **状态**:✅核心 — 真正配置在 `hermes-home/claude-code/`(大脑的 git 仓,不在本 repo);机制见 [`../../../docs/workmode-pattern.md`](../../../docs/workmode-pattern.md)。
