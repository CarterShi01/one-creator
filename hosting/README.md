# 托管（hosting）

托管是 OC 桌面客户端的一部分：在这台电脑上从 OC 领「托管」任务，用 Agent Client Protocol（ACP v1，stdio）
启动这里已装好并登录的 Agent，一轮轮推进到验收通过。没有桌面的服务器用同一个组件的独立包（`oc-hosting`）。
设计见 [自动化两条线 · 详细设计](../docs/briefs/automation-two-lines-detailed-design.md) 第二节。

| 目录 | 内容 |
|---|---|
| `oc_hosting/` | 组件本体（只用标准库）：接入、租约客户端、驱动循环、ACP 引擎、stdio MCP 转发器、控制面、命令行 |
| `oc_hosting/engine/acp_protocol.py` | 用到的全部 ACP 消息形状（一处，待第 0 步核对） |
| `oc_hosting/catalog.json` | Agent 目录，`hands/adapters/directory.json` 的副本（测试保证一致） |
| `packaging/build.py` | 只构建受控机器上的内部 wheel 输入；wheel 不得进入用户包 |
| `../deployment/official/hosting_bundle.py` | 内置 Python 并把组件编译为平台机器码（四个平台） |
| `../deployment/official/hosting_release.py` | 扫描源码泄漏、签名平台清单并生成无桌面服务器的安装器 |
| `tests/` | 单元（含假 ACP Agent `fake_acp_agent.py`）、端到端（真 OC MCP）、真实链路脚本 |

```bash
# 单元
cd hosting && ../.venv/bin/python -m unittest discover -s tests
# 端到端（主仓库虚拟环境）
PYTHONPATH=.:hosting:hosting/tests .venv/bin/python -m unittest hosting.tests.test_e2e_real_oc
# 正式机器码构建（要求干净 master 和发布机私钥）
CONTEXTOCTOPUS_BUILD_HOSTING_RELEASE=YES deployment/official/build-hosting-release.sh
# 仅构建内部输入（不可发布给用户）
python3 hosting/packaging/build.py --internal-wheels --out /tmp/oc-hosting-wheels
```

`oc-hosting run` 在标准输出逐行写状态：`{"event":"state","state":"starting|ready|degraded|stopping","reason":…}`，
`reason` 只取 `no-agent-ready`、`no-project-folder`、`oc-unreachable`、`disk-low`、`daily-cap-reached`。
日志只写标准错误与状态目录。`oc-hosting hosting` 是客户端用的控制面（一条 JSON 进、一条 JSON 出）。

遇到 Agent 要确认的操作，按本机的 `confirm` 档位处理：`ask`（每次问）、`project-files`（默认：项目文件夹内的读、搜、改
直接允许，其余问）、`never`（都不问，只建议在专用虚拟机里用）。要问时经 `work/claim/ask-human`
（`kind="permission"`）在 OC 里问人，回答回到会话里。

Windows Observer 只通过严格的脱敏报告进入中心 OC。下列提交命令运行在已连接
OC 的托管组件上（`oc-hosting`）；Windows Agent 只生成这份脱敏 JSON：

```bash
# 先离线校验，不访问 OC
oc-hosting field-report validate windows-observation.json

# 以问题指纹幂等创建一个手工 Task
oc-hosting field-report submit windows-observation.json

# 或幂等附加到已经约定的中心 Task
oc-hosting field-report submit windows-observation.json --task-id 6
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
oc-hosting set worktrees always
oc-hosting field-report route windows-observation.json --task-id 7 \
  --agent codex --confirm-fingerprint <validate-返回的指纹>
```

`route` 拒绝 severity 为 `none` 的健康观察、未附在来源 Task 上的报告、自动
Task 继续生成自动 Task，以及指纹不一致。它只幂等创建固定到本机和 Agent 的
lab 修复 Task；不会合并、发布、开放下载或填写 founder acceptance。

托管的消耗边界保存在本机，中心 OC 不能远程调高。默认每天最多启动
8 个任务、单任务最多运行 180 分钟，并要求项目所在磁盘至少保留 5 GB：

```bash
oc-hosting set max_tasks_per_day 8
oc-hosting set max_task_minutes 180
oc-hosting set min_free_disk_gb 5
oc-hosting status --json
```

每日计数随私有状态持久化，重启不会绕过；到达每日上限后不再领取任务，
单任务超时会停止会话并把任务转交人工，磁盘不足则不消耗每日额度并退避重试。
