# 当前端到端验证

`e2e/` 只保留当前架构的三层发布验证：

- `capability/`：从运行中的 OC App 枚举公开 Contexture 工具，检查能力基线漂移。
- `capability/boundary.py`：鉴权、读写、未知引用和 Project scope 负例。
- `golden/`：手动 Agent×多 Session、Task 自动化、Resident Schedule/外部事件三条真实旅程。

常用命令：

```bash
bash e2e/run.sh contract
bash e2e/run.sh capability
bash e2e/run.sh boundary
bash e2e/run.sh full
```

`contract` 免费且不调用模型；`full` 是严格的真实 Provider/真实费用发布回归，任一前置条件缺失或
旅程未到业务终态都会失败。也可用
`bash e2e/run.sh golden --mode contract|full --journey hand|automation|resident` 单独运行。

GJ02 会在专用测试 Project 上创建并启用一次性 Automation Lane 和 Project Policy，验证 Lane 实时解析、
依赖阻塞、Prefect Flow、`origin=automation` 的 Task Session binding 与 Task Context；结束时恢复原 Policy、
禁用 Lane 并归档 Task。Prefect 不发布宿主端口：本机默认经 `oc-work-automation` 容器的内部网络读取
标准 Prefect API；非 Compose 环境可显式设置 `OC_GOLDEN_PREFECT_URL`。

能力和边界探针默认连接 `$OC_E2E_EP_ORCH`，否则从 `$OC_APP_BASE_URL` 推导，最后回退到
`http://127.0.0.1:8932/mcp`。凭据优先使用 `OC_APP_TOKEN` / `OC_E2E_TOKEN`，本地可从
仓库 `.env` 的 `OC_COCKPIT_TOKEN` 读取。凭据、transcript 和运行报告不得提交。

Golden Journey 的脱敏原子回执写到 `.oc/verification/<run>-golden/`。稳定结论进入测试、当前设计或
ADR，不提交历史批量日志。
