# Frontend（Cockpit）

Cockpit 是 OC 面向人的生命周期投影，不是业务后端或第二套权限系统。浏览器与桌面客户端都直接调用
OC App 的人类 API `/v1/*`（会话 cookie `oc_session`，`/v1/me`、`/v1/auth/*`、`/v1/server-info`、
`/v1/system/role-map`）；页面所需的组合由客户端视图层在本地完成；所有业务裁决仍由 owner Module 完成。

```text
Web / Client → workspace/（视图层 query/views）→ OC App /v1/* → Module API
```

目录：

- `contract/`：Workspace kernel 与两端共用的 TypeScript 合同；
- `frontend-core/`：路由与工作面解析；
- `workspace/`：不依赖平台入口的共享产品 kernel（路由、身份门、查询/状态、`query/views` 视图层、UI 与全部业务工作面）；
- `client/`：客户端界面（`@frontend/client`；整体打包进 Electron 安装包，由 `frontend/client/host`（Electron 主进程与打包）的 `npm run app:build` 复制到 `frontend/client/host/app`，从 `oc-app://workspace` 加载）；
- `web/`：网页版（浏览器/手机 `/m`、`/setup` `/link` 设备接入）、UI contract 与系统 Persona Journey。

服务端部署见 `deployment/server`（Edge 只提供网页版静态文件并把 `/v1`、`/mcp`、分发路径转给 OC App）；
官方账号与身份服务见 `official/identity`。

桌面完整工作台的一级入口为 Agent、项目、团队、工作、自动化、运行中心、用户中心。
`system` 和既有地址保持兼容；项目下是全部项目 / 类型管理，团队下是我的团队 / 专家市场。
类型目录只投影 `Project.types` 和已接纳的 Team Role；类型应用仍走 Project CAS。
用户中心的收发件箱归 Account sharing，与 Automation 的 Agent 工作消息独立。

私有 Web / 手机默认进入 `/m` 的轻量工作台：待处理、工作进度与已完成结果、回答 / 停止、
只读项目资料、分享草稿与必要账号管理。旧 `/cockpit?...` 链接映射到对应轻量位置，
类型 / Team 治理 / 重图编辑等显示桌面交接并保留原地址，不复制桌面功能区或原生按钮。
官网和官方账号站点仍在 `official/`，不会默认代理或汇总私有实例业务。
界面缩减不替代服务端授权，也不撤销 HTTP / MCP / OAuth / setup / link 协议。

分享草稿和可编辑附件副本保存在当前实例。只有用户明确核对收件人、正文、文件范围、revision、
digest 与隐私后才能发送；Agent 修改动作只复制资源引用、版本和任务。附件编辑不改源项目，
更新源快照或编辑附件都会使旧发送确认失效。收件 / 市场采纳均先做真实领域预览。
附件可通过只读 `draft-package` 下载本地不可变 ZIP 完整复核，不上传官方或改来源；
下载会重新核对草稿 revision / digest，且可用时校验 ZIP SHA256。
HTTP postcommit 错误保留 `committed / retry_safe / result`：已发生更改不显示成未发送 / 未导入，
不自动重试或另建资源。仅 Team 已接受但发布待完成的明确错误允许人工重试原 preview_id / digest；
403 / 404 / 410 等权威拒绝保持原状态码。
mailbox / item 的可选 `local` 来自当前实例 SQL，不上传中心；导入 A 不代表导入 B。
详情只读恢复原 import preview / result，已应用或待核对记录不能再次提交。
默认重开沿用既有回执，仅明确不同 target_slug 才新复制。专家目录由后端提供 5 个真实包，
兼容 harness 是声明而非模型逐一实测；captured 来源显示你添加的成员 / 内容，不写死草案来源。
外部 Agent 在自己的客户端管理模型、Session、MCP 和 Connector；Cockpit 不提供供应商聊天 relay。

权威设计见 [`docs/design/30-interfaces/cockpit.md`](../docs/design/30-interfaces/cockpit.md) 与
[`docs/briefs/contextoctopus-frontend-restructure-design.md`](../docs/briefs/contextoctopus-frontend-restructure-design.md)。

常用验证：

```bash
npm --prefix frontend/workspace run typecheck
npm --prefix frontend/workspace test
npm --prefix frontend/client run build
npm --prefix frontend/web run verify
bash e2e/run.sh check
```

前端 clean install 顺序：`workspace` → `client` / `web`，每个目录都有独立 `package-lock.json`。
