# 客户端优先架构与整体交互：执行记录

日期：2026-11-07。初始基线 `11bdcb5b`，实施结束前合入远端最新
`f86e5c66bde56df6fb19c0700c469ec6a764ab04`，保留新增的三档 Agent 接入能力与指引。
原生宿主版本：`0.4.1`，未签名 Windows 开发预览。

## 交付

- 与 Web 平级的 `cockpit/desktop` 是完整客户端前端入口，独立 package/lock/构建/质量门。
- `cockpit/workspace` 提取既有身份门、路由、实体、Query/Mutation、UI state、布局与基础组件；
  `frontend-core` 保持纯 TypeScript。客户端不 import Web 源码，共享内核不反向 import 平台入口。
- Web 保留 browser/mobile/Account/setup 适配及旧桌面提示兼容入口；不删除已有功能。
- 桌面与 Web 构建及发布指针分离。`deploy-desktop.sh` 只发布客户端，不重建/替换 Web，
  校验源文件哈希后原子激活，并保留已打开客户端可能引用的旧哈希资源。
- 仍使用所选 OC HTTPS origin 与原有 cookie/CSRF/SSO/业务 API。没有本地 API relay、第二业务数据库、
  新的 Agent 安装入口或原生管理 IPC 暴露。
- 保留五个一级分类及全部二级/对象内功能；单分类展开/预览，重复 Agent 导航按需要显示，
  项目目录可收起并释放 240px，窄窗采用 HTML dialog，关闭/选择恢复焦点。
- 原生 48px 标题栏集成 Windows 原生窗口控件与完整 OC 菜单；macOS保留原生交通灯与系统菜单。
  右上显示当前主 OC 地址/角色/可达性；产品路径栏 40px，侧栏 216px/收起 56px，账户与工具更紧凑。

完整功能盘点、架构选择与不删功能验收见[设计](../briefs/oc-client-first-interaction-design.md)。
源码迁移清单与接口见[Workspace 内核](../../cockpit/workspace/README.md)、
[客户端入口](../../cockpit/desktop/README.md)。

## 实际验证

| 检查 | 结果 | 边界 |
|---|---|---|
| 客户端独立 build/typecheck/lint、内核 lint/架构门 | 通过 | 产物扫描 151 个 mapped source，无 Web 模块 |
| 全部客户端业务/交互契约，独立客户端服务 | **49 通过** | 包含全部注册入口、实体页面、代表性写入、目录/导航/焦点/窄窗/无障碍 |
| Web 兼容桌面契约与 core 路由/state 契约 | **69 通过** | 52 桌面/兼容用例 + 17 core，浏览器/mobile Push 保留 |
| 最新远端三档 Agent 接入 setup 回归 | **11 通过** | 新接入指引未被提取架构覆盖或丢弃 |
| 原生 Node 契约 | **26 通过** | 可信 frame、封闭动作、URL、账户、布局与资源 |
| 原生 onboarding/account 实际 Electron 流程 | **11 通过** | 新 OC 菜单、标题栏控件预留、身份、SSO、连接/恢复 |
| 独立客户端 HTML 在实际 Electron 中 | **1 通过** | 检查独立 HTML marker、完整导航/对象 Tab、真实目录宽度差至少 200px、关闭焦点、历史与无 Node/IPC |
| 最新源 Windows bundled runtime/package 检查及实际启动 | **通过，1 启动用例通过** | 独立用户状态；不依赖已有后端 |
| 清洁 Linux pinned Node 容器 client-only 构建 | **通过** | 独立 `desktop-artifact` target；没有 Web build/source，依赖从 lock 恢复 |
| 实际 hosted + Personal nginx HTTP | **通过** | 客户端/Web不同 HTML，独立 immutable assets，未知资源404，缺客户端503，Account/API边界保持 |
| Bash 发布/安装脚本语法 | **通过** | 未在部署机执行发布 |
| 当前文档与路径锚点、严格生命周期校验 | **127 ADR 通过** | 三处无关研究归档建议保留 |

测试使用既有 API fixtures 验证真实前端与交互，不把它们称为真实 Provider 执行或生产身份验收。
Web core/setup 测试中未提供的 `/api/home` 可出现预期本地 proxy 不可达日志；上述测试仍全部通过。

## 捕获并修复的问题

- 共用树展开 state 的 setter 对未改变状态也广播更新，新增布局消费者会触发循环渲染。
  增加幂等判断，并验证重复展开/关闭不重复通知；功能状态语义不变。
- 旧测试断言 224/64px 侧栏、48px产品栏；更新为实际新设计 216/56px 与40px，并测量而非只看 CSS。
- 完整导航旧用例要求同时展开所有分类；新用例遍历所有展开状态收集每个既有 navigation ID，
  验证全部仍可达而不是删项。
- 新共享源曾要求本机 sibling 依赖；CI/Docker 现在明确先恢复内核依赖，并用清洁容器实际构建验证。
- Docker context 排除嵌套依赖、增量缓存与本地环境文件，避免本机缓存冒充干净构建。
- 文档/视觉契约锚点从 Web 源迁移到共享内核；历史 ADR 与无关用户文件没有重写。

## 安装包与预览

`desktop/dist/OC-0.4.1-win-x64.exe` SHA-256：
`154C6CDB012431F374754010411DAFD1EB7D3E37545BEB8BFB7B8B29815796FE`。

最终测试数据预览包括宽窗项目 DAG、900px 项目选择层及实际 Electron 工作面。
保留在会话交付区，不提交生成图片或测试 profile。工作面图片不包含单独的原生标题栏。

## 部署与未宣称完成的事项

首次迁移需要客户端产物独立目录、HTTP-context map 与静态 alias；普通 Web 产物保留。
之后客户端可单独发布/回滚，不需要发布 Web；完整发布流程分别激活两个指针。
仅更新原生安装包不等于部署了 OC 上的客户端前端。

本机未进行生产部署、真实多机/Provider验收、Mac 实机验收或签名/notarization。
发布脚本只做了语法校验，静态交付用本地隔离 nginx 验证。官网旧下载目录保持不可变，
没有把新的 Windows 开发包伪装成已发布双端正式版本。
