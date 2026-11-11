# OC 自动驾驶（OC Autopilot）

只在想让 Agent 自己干活时才需要：装在跑 Agent 的机器上，从中心 OC 领「自动驾驶」任务，让本机 Agent 一直干到验收通过。支持 Omnigent 能驱动的全部 Agent。
决策见 [ADR 0155](../docs/adr/0155-oc-autopilot-unattended-runner-on-agent-machines.md)，设计见
[详细设计](../docs/briefs/oc-autopilot-detailed-design.md)，测试机清单见 [交接](../docs/briefs/oc-autopilot-handoff.md)。

| 目录 | 内容 |
|---|---|
| `oc_autopilot/` | 自动驾驶本体（标准库 Python）：接入、租约客户端、驱动循环、Omnigent 引擎、定时、服务、命令行 |
| `omnigent/` | 精简版 Omnigent：锁定的上游提交、精简补丁、带哈希的最小依赖锁 |
| `packaging/build.py` | 只构建受控机器上的内部 wheel 输入；wheel 不得进入用户包 |
| `../deployment/official/autopilot_bundle.py` | 内置 Python/依赖并把产品模块编译为平台机器码 |
| `../deployment/official/autopilot_release.py` | 扫描源码泄漏、签名平台清单并生成无系统 Python 依赖的安装器 |
| `install.sh` | 已停用的旧源码安装器（只会 fail closed） |
| `tests/` | 单元、端到端（真 OC MCP）、真实链路脚本 |

```bash
# 单元
cd autopilot && PYTHONPATH=.:tests python3 -m unittest tests.test_driver tests.test_parts tests.test_field_report
# 端到端（主仓库虚拟环境）
PYTHONPATH=.:autopilot:autopilot/tests .venv/bin/python -m unittest autopilot/tests/test_e2e_real_oc.py
# 正式机器码构建（要求干净 master 和发布机私钥）
CONTEXTOCTOPUS_BUILD_AUTOPILOT_RELEASE=YES \
  deployment/official/build-autopilot-release.sh
# 仅构建内部输入（不可发布给用户）
python3 autopilot/packaging/build.py --internal-wheels --out /tmp/oc-autopilot-wheels
# 刷新依赖锁
python3 autopilot/packaging/build.py --lock --uv "$(command -v uv)"
```

正式用户包目前明确支持 Linux x86_64 与 arm64。它是自包含的，不要求
Docker、系统 Python、venv、uv、PyPI、GitHub 或 GHCR。macOS/Windows 必须在各自
机器码包完成构建与真机验收后才能加入签名平台清单，不能由安装器猜测兼容。

Windows Observer 只通过严格的脱敏报告进入中心 OC。当前正式
OC Automation 包仅支持 Linux，所以下列提交命令运行在已连接中心 OC
的 Linux Autopilot 上；Windows Agent 只生成这份脱敏 JSON。这不代表
Windows OC Automation 已经发布：

```bash
# 先离线校验，不访问 OC
oc-autopilot field-report validate windows-observation.json

# 以问题指纹幂等创建一个手工 Task
oc-autopilot field-report submit windows-observation.json

# 或幂等附加到已经约定的中心 Task
oc-autopilot field-report submit windows-observation.json --task-id 6
```

报告 schema 为 `oc.windows-field-observation/1`。它只接受机器与版本摘要、
最短复现、期望/实际行为、候选结果、founder verdict，以及已脱敏 evidence
的文件名和 SHA-256；未知字段、聊天记录、凭据形态、未脱敏 evidence、链接
文件都会在网络调用前被拒绝。提交只创建 `manual + unattended=false` Task 或
评论，不会把 Observer 提升为自动修复、合并或发布者。

负责人核对一个真实缺陷后，可以把**同一份**报告显式路由给本机 Fixer。
先把该 Project 映射到 Git 仓库并强制隔离 worktree，然后原样填写离线校验返回的
64 位指纹：

```bash
oc-autopilot set worktrees always
oc-autopilot field-report route windows-observation.json --task-id 7 \
  --agent codex --confirm-fingerprint <validate-返回的指纹>
```

`route` 拒绝 severity 为 `none` 的健康观察、未附在来源 Task 上的报告、自动
Task 继续生成自动 Task，以及指纹不一致。它只幂等创建固定到本机和 Agent 的
lab 修复 Task；不会合并、发布、开放下载或填写 founder acceptance。

自动驾驶的消耗边界保存在本机，中心 OC 不能远程调高。默认每天最多启动
8 个任务、单任务最多运行 180 分钟，并要求项目所在磁盘至少保留 5 GB：

```bash
oc-autopilot set max_tasks_per_day 8
oc-autopilot set max_task_minutes 180
oc-autopilot set min_free_disk_gb 5
oc-autopilot status --json
```

每日计数随私有状态持久化，重启不会绕过；到达每日上限后不再领取任务，
单任务超时会停止会话并把任务转交人工，磁盘不足则不消耗每日额度并退避重试。
