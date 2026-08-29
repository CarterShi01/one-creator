# OC App 端到端验证

`e2e/` 从公开入口验证 OC App 单一 facade、Cockpit、Distribution package 与真实用户旅程。
权威的全仓验证顺序见
[`docs/design/80-verification/verification.md`](../docs/design/80-verification/verification.md)。

## 结构

```text
e2e/
├── run.sh                 # cases/journeys 的统一入口
├── CASES.md               # 用例目录
├── cases/                 # 快速、确定性的功能断言
├── journeys/              # 当前跨能力旅程与静态安全闸
├── journeys/lib/          # M 轴旅程的隔离 actor/浏览器公共件
├── golden/                # Hand / Runner / Resident 三条发布级黄金旅程
├── capability/            # 能力面与边界探针
└── report/                # 本地运行报告（运行产物不提交）
```

旧 `scenarios/s*`、`scenarios/p*` 平行 runner 已退役；新增覆盖只放在 `cases/` 或 `journeys/`。

## 常用命令

从仓库根目录运行：

```bash
bash e2e/run.sh list
bash e2e/run.sh audit
bash e2e/run.sh dry
bash e2e/run.sh dry --only EQ09,LN06
bash e2e/run.sh golden --mode contract
bash e2e/run.sh golden --mode full
bash e2e/run.sh capability
bash e2e/run.sh boundary
```

- `audit` 校验 `CASES.md` 与可运行用例一致，并执行命令覆盖、工作区隔离闸。
- `dry` 不应调用计量模型；需要活服务的探针在依赖缺失时明确 skip。
- `live`/`llm` 会调用真实模型，必须由操作者显式选择，并建议用 `--only` 限定范围。
- `golden --mode contract` 免费验证三种使用方式的确定性契约；`--mode full` 是严格、计费的
  架构发布验收，必须让 Hand、无人 Runner、常驻 Hermes 三条真实路径全部到达业务终态。
- `capability` 对部署态公开工具面做只读全扫描并检查基线漂移；`boundary` 验证鉴权、读写、
  namespace 与 principal scope 负例。
- `record` 用于回填人工浏览器断言；`report` 重渲染某次结果。

## 端点与鉴权

所有手通过同一个 OC App MCP 端点通信，默认是 `http://$OC_TS_IP:8932/mcp`。数据范围由
principal-scoped Bearer 决定，不再通过第二端口或旧服务名区分。

优先使用显式的 `OC_APP_TOKEN` / `OC_E2E_TOKEN`；本地运行器也可从仓库 `.env` 读取
`OC_COCKPIT_TOKEN`，边界测试可另用 `OC_RUNNER_TOKEN`。不要把 token、真实 IP 或运行报告提交。

## 安全边界

- 模型 actor 只在临时 clone 中运行，并移除 remote。
- 成本门、临时 HOME 与可写 fixture 都位于本轮临时目录，由 trap 精确回收。
- E2E 只调用 OC App 的公开 Contexture 网关，不导入内部模块构造旁路。
- 新增 shell 旅程后必须跑 `bash e2e/run.sh audit`；其中的 workspace safety gate 会阻止已知的
  live repo 写入、危险 Git 恢复和无隔离模型执行。

## 报告

传统 cases 结果写到 `e2e/report/`；黄金旅程的原子回执和逐步日志写到
`.oc/verification/<run>-golden/`。报告是诊断产物，不是源码或架构真相；需要长期保留的结论应
提炼到测试、ADR、设计文档或 `docs/TODO.md`，而不是提交整批运行日志。
