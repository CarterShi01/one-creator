# OC 自动驾驶（OC Autopilot）

装在跑 Claude Code / Codex 的机器上，从中心 OC 领「无人值守」任务，并让本机 Agent 一直干到验收通过。
决策见 [ADR 0155](../docs/adr/0155-oc-autopilot-unattended-runner-on-agent-machines.md)，设计见
[详细设计](../docs/briefs/oc-autopilot-detailed-design.md)，测试机清单见 [交接](../docs/briefs/oc-autopilot-handoff.md)。

| 目录 | 内容 |
|---|---|
| `oc_autopilot/` | 自动驾驶本体（标准库 Python）：接入、租约客户端、驱动循环、Omnigent 引擎、定时、服务、命令行 |
| `omnigent/` | 精简版 Omnigent：锁定的上游提交、精简补丁、带哈希的最小依赖锁 |
| `packaging/build.py` | 构建发布包（`oc-autopilot-<版本>.tar.gz`、`SHA256SUMS`、`LATEST`、`install.sh`） |
| `install.sh` | 用户级安装（无 root） |
| `tests/` | 单元、端到端（真 OC MCP）、真实链路脚本 |

```bash
# 单元
cd autopilot && PYTHONPATH=.:tests python3 -m unittest tests.test_driver tests.test_parts
# 端到端（主仓库虚拟环境）
PYTHONPATH=.:autopilot:autopilot/tests .venv/bin/python -m unittest autopilot/tests/test_e2e_real_oc.py
# 构建
python3 autopilot/packaging/build.py --out dist/autopilot --uv "$(command -v uv)"
# 刷新依赖锁
python3 autopilot/packaging/build.py --lock --uv "$(command -v uv)"
```
