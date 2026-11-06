# Hermes 单目录源码隔离

日期：2026-11-06。阶段一部署分离提交：`1722e21498e7123d79ae062f7f4eb719d8b79f05`。
本说明描述第二阶段代码边界，不表示实际容器、模型或线上数据迁移已验收。

## 一、目标和处置

Hermes 继续独立常驻、处理日常工作。专用实现集中在本目录，便于以后单独迁仓或替换供应商；
OC 的 Project、Work、Team、审批、结果和审计不随之迁移或删除。产品通用隔离测试、公开协议和
历史研究可留在原位置，它们不是 Hermes Runtime 的依赖。

| 内容 | 当前所有权 |
| --- | --- |
| 五角色运行、native hook、MCP sender、outbox | 本目录运行代码 |
| 上游 source locks、checkout、补丁物化、镜像 overlay | [build/](build/source_manager.py)；checkout/output 均在本目录 |
| 独立私有 UI、package/lock、构建和 transport 测试 | [ui/](ui/README.md)，不依赖 Cockpit 源码 |
| 显式选择的 Hermes 客户端、安装器与历史分发包 | [client/](client/README.md)，退出产品默认 catalog |
| 退役 OC 适配器、Storage 管理工具 | [compat/](compat/README.md)；旧管理源码仅非执行归档 |
| 双侧公开 MCP 验证 | [tests/integration/](tests/integration/README.md)，显式集成测试而非运行依赖 |
| 原生 Home、Session、Routine、凭据和备份 | 独立部署 owner 私有管理，不入 Git 或 OC 产品 Catalog |

## 二、双向依赖合同

- OC 产品默认 Python、UI、CLI、Compose 和发行制品不导入或携带本目录的专用实现。
- Hermes 运行/构建不导入 OC、Storage、Ops、Distribution、Hands 等产品私有模块，不读其数据库。
- 双方只通过公开 MCP 和独立普通身份连接。真实 ref 来自 discover/open，能力上报不授予额外权限。
- 原生 Routine 和执行账本仍由 Hermes 持久化；每对象上报序号与本地队列序号独立，重试不重复写。
- 旧 UI 和管理工具保留为不可执行档案，不通过 runpy/importlib/exec 或改后缀恢复自动运行。

## 三、验收入口

产品侧使用通用 source/import-graph、产物清单和 repo-less 检查；测试会建立真正没有本目录的临时源码树。
Mock 侧只复制本目录，再拒绝产品模块导入，验证独立 source preparation、UI 和原生执行元数据桥。
离线用例使用临时数据库、loopback HTTP 和假模型边界，不访问实际用户 Home。

关键产品门禁位于 [product_source_boundary.py](../tools/verification/product_source_boundary.py) 和
[product_artifact_gate.py](../tools/verification/product_artifact_gate.py)；不是对历史文档 grep 为零。
独立 UI 入口见 [ui/README.md](ui/README.md)，源准备与角色操作入口为
[mock/operate.py](mock/operate.py)。

## 四、部署交接

部署机先拉取最终 master 并记录完整 commit，然后按
[部署手册](../docs/runbooks/hermes-mock-deployment.md) 依次核对独立 source、UI、私有 env、五身份与
五角色 Home/state。新的 UI 构建位置为本目录的 ui/，不能继续调用 Cockpit 的旧 mock 构建脚本。
core 不再包含 Hermes source locks，不能用产品 source-manager 的 prepare all 获取 mock 上游。

本次不操作线上服务，不搬用户数据、不撤销有效身份、不删除旧卷。部署机负责真实架构镜像、卷与
UID、HTTPS/浏览器、原生模型、普通身份权限、日程接续和恢复验收。Mock 不下线；只收口旧耦合入口，
按任务明确单一触发者，避免双跑。替换供应商由 owner 决定，也允许多个 Agent 并存。
