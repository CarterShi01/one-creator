---
doc: report
report_kind: handoff
title: "NAV：导航、用户中心、类型目录、专家市场及轻量端开发交接"
status: in-progress
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
summary: "导航、类型目录、5包专家市场、用户中心与分享纵切已完成；主控CAS已真实装配，旧完整Web壳及独占包装已删除，记录轻量Web源图、保留调用链、精确构建证据与未执行验收。"
---

# 导航与 UI 工作包交接

> 2026-11-27追补：发送后可复制官网链接，官网选择目标 OC 后进入对应本地预览；
> 新增分享协议分支保留原连接同意，Web/手机不恢复 Team 治理。
> 本文的42项轻量端、138模块/433,547B等保留首轮阶段证据；
> 最新验证与产物数据见[主交接补齐章节](report-handoff.md#官网链接分享与导入接入追补2026-11-27)。
> Web/手机裁剪本身不得改变客户端既有能力和行为，客户端新分享接入属于独立新增需求。

日期：2026-11-26。实际开发分支：`feat/product-evolution-20261126`。
本包未切分支、stash、commit、push、回滚或部署生产。当前状态供主控装配和用户 review，
不是已经完成测试机或真实对外发送验收的声明。

## 1. 已实现

| 范围 | 持久实现 |
|---|---|
| 运行中心 | 一级“主机”改为“运行中心”，保留内部 `system`、既有 URL、概览 / 文件 / 成员 / 运行状态及健康 / 架构详情。没有挪动实例访问治理。 |
| 用户中心 | 独立一级入口，收件箱 / 发件箱 / 账号信息 / 账号绑定。右上角账户菜单可进入；帮助映射账号章节。完全不复用 Automation 消息。 |
| 导航合同 | 更新 frontend-core、SurfaceWorkspace、面包屑、命令目的地、平台可用性、手工 Surface 清单与历史 URL fixtures。项目 / 团队详情归属其“全部项目 / 我的团队”叶子；目录和新页各有独立 Surface，不同时高亮两个二级项。 |
| 项目类型 | 基于现有 `Project.types` 和已接纳 Team Role 展示来源、版本、方法、兼容 harness、可见引用项目及缺失。未使用的普通 Role 标为候选，不冒充内置类型。 |
| 类型变更 | 页面通过 Project revision/CAS 应用或移除类型，保留其他类型；前后类型并集有缺失时阻断移除绕过。创建类型成员提交现有 `oc.team-graph-draft/1`，编辑方法回既有团队页。没有新建 Goal 模型或 Type registry。 |
| 专家市场 | 真实调用精选目录 API，支持多词查询 / harness，展示来源、版本、许可、摘要、服务器报告的安装状态；真实预览文件 / 依赖 / 冲突，再人工提交同一个预览。支持现行 5 个真实包，兼容只是包的声明，不声称模型 / Agent 逐一实测。未配置官方分享不阻断本地精选目录。 |
| 分享入口 | Project / 已接纳 Team 成员的现有动作目录 direct handler 生成本地草稿。项目可选路径；长期文档从逻辑 genre 路径映射为 owner 的 `documents/<genre>/...`。Team 使用准确来源 `team/<name>`，不猜 `team://`。 |
| 发件箱 | 本实例草稿、发送中 / 失败 / 未知 / 已发送状态，主题 / 正文 / OC 收件账号编辑、CAS 保存、显式刷新快照、删除确认、人工发送。没有自动 Send 或自动重试。 |
| 附件文件 | 清单可点击预览；通过新增 draft-file API 读取和编辑同一份草稿附件副本，UTF-8 按字节限制 1 MiB。二进制、截断和大文件明确只读；不调用源项目写接口。保存更新 revision / digest、清除旧发送确认。 |
| 完整附件包复核 | 桌面 / 手机均可通过只读 draft-package 下载本地不可变 ZIP，复用平台 saveFile；不截断二进制 / 大文件、不上传官方或改来源。保存前重读 revision / digest，可用时核对 ZIP SHA256；账号 / 实例切换或包不符不保存。 |
| 人 / Agent 协作 | 只复制真实草稿资源 ref、revision 和修改任务，附件也可复制指定文件任务；不复制私有正文 / 文件内容，不提供 Agent Send。后台新 revision 不会被借来覆盖未提交的人类修改。 |
| 人工最终发送 | 展示保存版本、收件人、正文、文件范围、来源版本、包 digest、大小、有效期、隐私和撤回局限；勾选并亲自点击后才调用 Send。再次读取 status，服务端仍负责授权。 |
| 收件与导入 | 官方有界 mailbox cursor 分页；明确来源实例，真实 item / preview / commit。缺依赖、冲突、到期均阻断；`partial` 显示暂停目标、已写文件和原因，不一律报成功；`replayed` 显示同一预览回执。 |
| 本实例持久状态 | 列表 / 详情显示私有 SQL 的尚未下载 / 已下载 / 待核对 / 已导入 / partial / failed，A 导入不代表 B 导入；刷新 GET 原预览，已应用回执只读且可链接既有项目，不重下载或重复提交。只有人工明确不同目标才新复制；unconfirmed 或原预览拒绝时不提供新复制逃生口。 |
| postcommit 故障 | 保留 HTTP 错误的 committed / retry_safe / result，明确中心接受或领域更改已发生，不误报未发送 / 未导入，不自动重试或另建资源。仅 Team 已接受 / 发布待完成的明确错误可人工重试原 preview_id / digest；权威拒绝后停止。 |
| 账号信息 / 绑定 | 使用已核实的 `/v1/account/self`、`/v1/account/hands`、凭据撤销及 OAuth Agent disconnect；官方身份、当前成员、实例归属和设备 / 应用授权分开。官方管理是明确外链，不猜第三方绑定 API。 |
| 工作 | 桌面继续单看板 + 单任务详情 DAG，没有为对称恢复 Tab。轻量端已完成结果复用 `done` 列的真实游标分页，明确不含归档、不是全量历史。 |
| 私有 Web / 手机 | 默认独立 `/m` 场景入口：待处理、工作进度结果、回答 / 停止、只读资料、分享与必要账号。移除可达的手机 Team / 精确更新治理页，旧入口保留原地址并交接桌面。 |

新类型和专家页复用现有 ResourcePage 的纸框 / 功能区 / 右栏；没有编辑 CHANGE 所拥有的
ResourcePage、resource-data、activity rail 或通用 diff 文件，没有重新设计颜色。
手册 01-account / 04-project / 12-team 和前端说明已同步。

## 2. 主控准确接线清单

GET 类型目录和 2.2 的 Project CAS 人类 HTTP 路由均已由主控真实装配；
NAV 已补齐自己所属的两项 Python direct Action 和真实目录 fixture。
前端使用下面的准确合同，不猜 URL 或静态模拟业务。

### 2.1 只读类型目录

新增文件：

- `oc_app\modules\project\application\type_catalog.py`
- `oc_app\http_api\project_types.py`
- `oc_app\tests\check_project_type_catalog.py`

构造合同未变。主控已在真实 `ApplicationServices` 和现有 `module_queries` 完成：

```python
from oc_app.http_api.project_types import ProjectTypesHttpQuery
from oc_app.modules.project.application.type_catalog import ProjectTypeCatalog

services.project_types_api = ProjectTypeCatalog(services.project_api, services.team_api)
ProjectTypesHttpQuery(authenticate=authenticate, catalog=services.project_types_api)
```

HTTP adapter 的 `catalog` 注解已按主控调整，引用 public
`oc_app.modules.project.api.ProjectTypeCatalogAPI`，不再从 HTTP import application。
入口为既有 `try_handle(scope, send)`，仅处理该 GET，由共享 QueryController 认证并绑定 principal。
此精确合同已在主控要求提前接线时发送；本包再次实跑 public API 版本的 8 项检查通过，
没有覆盖主控新增的 Protocol 或组合根。

`GET /v1/projects/types` 返回：

```text
{
  schema: "oc.project-types/1",
  entries: [{
    key, title, description, role_ref,
    origin: "builtin" | "captured" | "missing",
    status: "resolved" | "missing",
    usage: "builtin-type" | "in-use" | "role-candidate",
    graph_version: {
      graph_id, node_id, revision, generation_uuid, skill_node_ids, reference
    } | null,
    skills: string[], compatible_harnesses: string[],
    projects: [{slug, title, revision: number, status, types: string[]}]
  }],
  projects: [{slug, title, revision: number, status, types: string[]}]
}
```

投影每次调用 Project / Team 自己的读取端口，遵守当前调用者的可见性；
Team 不可用明确失败，不把故障伪装成所有类型缺失。没有扩大人类元信息合同披露全局定义 digest。

### 2.2 Project CAS 人类 HTTP 路由

主控已在自己所属的 `HUMAN_ROUTES` 补齐真实写路径和 usage；NAV 本轮只读核对注册项存在，
未覆盖该热点。准确合同：

```python
ApiRoute(
    "POST", "/v1/projects/update", "project_api", "revise_project",
    accepts=("slug", "expected_revision", "types"),
)
```

前端请求：`{slug, expected_revision: number, types: string[]}`。
必须调用既有 `revise_project`，不要旁路 repository，也不要先替用户换成最新 revision；
授权、归档只读及新旧类型并集解析仍由 Project owner 裁决。
主控报告真实 Space / HTTP CAS、旧 type 缺失、无隐式创建 / 内部字段、人类授权与提交后
evidence 错误共 4 项通过；这是主控实测证据，不混入 NAV 的 fixture / Python 类型目录计数。
主控另已报告 272 节点 / 4 Resource 原生 lower 跑通，完整 Team native 回归仍由其收口。

### 2.3 动作目录

已在 `oc_app\capabilities\project\actions.py` 与 `team\actions.py` 注册两个 direct Action，
未触碰集中 `capabilities/actions.py` 或 CHANGE 的 Role / 引导文件。无需主控重复新增：

| 字段 | Project | Team |
|---|---|---|
| module | `project` | `team` |
| name / ref | `share-draft` / `project/share-draft` | `share-draft` / `team/share-draft` |
| title | `生成分享草稿` | `生成分享草稿` |
| kind | `direct` | `direct` |
| target | `project` | `member` |
| command | `project.share-draft` | `team.share-draft` |
| group / order / icon | `use` / `35` / `send` | `use` / `35` / `send` |
| requires | 无需限制为未归档；只读导出由 owner 授权 | `("member.accepted",)` |
| hint | 本实例生成附件快照，去发件箱核对，不上传 / 不发送 | 同上，范围为所选已接纳成员及允许携带的定义闭包 |

前端 handler 已在 ProjectPage / TeamPage 的原注册表实现。不能将最终 Send 注册为 Agent Action。
`action-catalog.fixture.json` 已与实际 `ActionCatalog().list_actions(kind="all")` 逐字段核对：
54 项 = 31 Agent + 23 direct；legacy 默认查询仍只有 31 Agent Action。
桌面分享纵切不再覆写两个假的 Action，而直接使用这份真实目录，选中 Project / 已接纳成员生成草稿均通过。
新增两项均没有 sentence / uses / Skill，不发布任何 Agent Send。
本包没有改 `bootstrap/services.py`、`http_api/application.py`、`http_api/routes.py`、
Account sharing 后端、official 或主控 / CHANGE 的 capability 热点。

### 2.4 Account owner URI 和 mutation 失效

不是新开一个与授权流脱节的 SSE：

- 草稿 / 正文 / 附件 / mailbox / status 使用独立 `account-sharing` query；
  账号投影使用 `account-center`，不借用 Automation key。
- `resource="account", resource_id="principal://当前用户"` 经标准事件适配进入既有
  `invalidateClientIdentity`：撤掉旧私有缓存、重新确认 principal、再读取新 query。
  单测覆盖新 key 的清除和重新读取。
- 类型目录及来源版本放在现有 `space` owner 前缀，Project / Team 事件会重读；
  精选目录安装状态放在 `operations` owner 前缀，Team 变更会重读。Account 授权 fence 仍覆盖全部。
- 各次 mutation 显式刷新相应 owner query；文件编辑只更新草稿快照，不让 Project 页面误认为源文件被写。
- 创建先进入发件箱等待持久结果，正常回执再打开具体草稿。已加浏览器回归：
  **Account 事件先于 create 响应导致 epoch fence 时，身份重新确认后仍可从发件箱找到草稿**，
  没有放宽旧响应或跨账号 continuation 的保护。

## 3. 多端收缩不是隐藏导航

`frontend\web\src\app\App.tsx` 的实际私有入口是独立 MobileNextApplication 场景页。
本轮按“大量删减和清理”要求，已删除无入口引用的完整 CockpitNextApplication、
它独占的 SystemTopBar / CSS 以及两个无调用的 app / test 转发空壳。
不再为“历史 / 开发参考”保留可误接的重型 Web 实现；历史由 Git 保留。
共享 workspace 的完整桌面实现未删除，仍由 client 实际装配使用。

| 地址 / 工作面 | 私有 Web / 手机实际处理 |
|---|---|
| `/`、`/cockpit` | `/m` 待处理 |
| 项目集合 / 已选项目 | `/m/library`，已选对象和 `path` / `doc` 材料位置可恢复；不带重型编辑器 |
| Work / 任务 DAG 深链接 | `/m/work` 或 `?task=<id>` 的轻量任务进展、问题、控制和证据，不渲染图编辑 |
| 用户中心、草稿、附件路径 | `/m/user`；保留 folder / draft / share / `draft_path`，可刷新和前后退 |
| 类型管理、团队 / 市场治理、Agent 接入管理、运行中心 / 应用重型面 | `/m/desktop`，说明需桌面并保留原 canonical 地址；不静默打开一张冒充的轻量治理页 |
| 旧 `/m/review?...` | 明确桌面交接，完整保留原链接，不提交 Team / 精确更新 / Project knowledge 决定 |
| `/setup`、`/link` | 保留既有独立设备接入；机器授权回归已通过 |
| 官方 `/account`、`/console`、`/app` | 仍是明确官方账号边界；不代理本机私有业务到官方 |

轻量列表不是完整桌面筛选 / 分组 / 管理 UI 的镜像；保留的是上述具体对象和场景位置，
不声称复制每一种桌面列表状态。HTTP / MCP / OAuth 的领域能力与授权没有因 UI 收缩而撤销。
`surface=desktop` 也不会将私有 Web 变成受信桌面平台。

### 3.1 真实生产 bundle 证据

已经运行真实 Vite build，并在 `frontend\web\vite.config.ts` 增加构建期 owner 边界证明。
输出 `frontend\web\dist\private-web-bundle-evidence.json`，记录**实际 rendered modules**、
所有静态 / 动态 chunk 边和最终 JS 字节数；不是从源码搜索“没看到 import”推断。

最新补充孤儿源码 / 依赖清理，并实际 prune 四个旧 Web 安装后的真实构建证据：

- schema：`oc.private-web-bundle/1`
- 应用 JS：6 个 chunk，合计 **433,547 B**；与磁盘最终文件逐一核对一致。
- 实际渲染模块：**138**。
- 桌面 `workspace/src/surfaces` / `floorplans` 实现和 Cytoscape / Dagre 模块：**0**。
- 入口的动态分支仅为 DeviceSetupApplication 与 mobile-next 场景入口。
- 证据 SHA256：`315f6b3ea2fdcc1068e6e61a88443198567e4ce1009f8ff00f8aa8434370bdb6`。

| 当前产物 | 最终字节 |
|---|---:|
| `index-pwzKen0z.js` | 190987 |
| `BrandMark-8sBOJgWa.js` | 8769 |
| `DeviceSetupApplication-IdtKxMba.js` | 17193 |
| `mobile-next-gyFJ7sVZ.js` | 89037 |
| `product-entry-CvFx6l3u.js` | 64067 |
| `runtime-B2GIr1O7.js` | 63494 |

证据范围包含动态应用 chunk，不含另行构建的 service worker、字体和 CSS；不把这个值冒充总下载量。
生产 PWA 的当前静态 precache 为 22 项 / 707.50 KiB，也不包含 API / MCP 响应。
桌面产物仍实际含 `cytoscape.esm-DrtYDTsH.js`（434409 B）和
`cytoscape-dagre-BGBtWnCH.js`（44812 B），没有为了 Web 数字删除桌面图能力。
构建门禁针对 owner / 重型实现，不设置或追求一个虚构的字节阈值。
今后源码改变后须重建，文件 hash / 字节数随构建更新。
此次删除的是先前已不在产物中的孤儿，因此重建得到同一 433,547 B / 138 模块及同一 hash；
不把删除未打包代码虚报为新增压缩收益。

### 3.2 真正删除与仍有用途的调用链

本轮删除以下 5 个确证无应用调用的源码文件（Web `src` 文件数由 25 降至 20）：

- `src\app\shell\CockpitNextApplication.tsx`：真实 App、Storybook、client 均不引用。
- `src\app\chrome\SystemTopBar.tsx` 和 `system-top-bar.css`：只有上述旧壳引用，构成同一孤儿子图。
- `src\app\index.ts`：实际 bootstrap 直接 import `../App`，没有调用该转发模块。
- `src\test\index.ts`：只有 `export {}` 且无调用，没有保留测试用途的实现。

仅用于防止外部 Agent 旧绑定回流的静态校验，曾把已退役壳当作必存源文件；
`tools\verification\check_external_agent_core_exit.py` 的清单已改为真实 `App.tsx` /
`MobileNextApplication.tsx`，没有放宽禁止绑定的规则，完整 gate 实测通过。

Web 的 `package.json` 及 lock 移除直接 `cytoscape / cytoscape-dagre / @types/cytoscape / zustand`；
离线同步 lock 后又实际 `npm prune` 删除四个本地旧安装，再完成类型 / 生产 / Storybook 构建。
没有变更剩余依赖的版本；local workspace snapshot 的 Node engine 仅随现有 owner 的 22.12 要求同步。
删除无调用的 full-workspace Vite / TS alias，以及不再有 Web 直接实例的 Zustand root dedupe。
workspace 自己仍声明并从 `frontend\workspace\node_modules` 解析图与状态依赖，不误称整个产品不再需要它们。

保留内容不是历史占位，有以下真实调用：

| 保留项 | 实际调用链 / 理由 |
|---|---|
| 轻量产品 | `index.html → app/bootstrap/main.tsx → App → mobile-next/index → MobileNextApplication → 四场景页`；每一 Web 本地源码均可由产品 HTML 或单独 worker 根到达。 |
| 人类登录 | `MobileNextApplication → MobileAdmission → shared admissionApi → /v1/auth/start`；共享 cookie / principal fence 不另造授权。 |
| setup / link | `App.isDeviceSetupEntry → DeviceSetupApplication → deviceAuthorizationApi / admissionApi`；已参数化验证两入口的 OAuth return_to、拒绝及一次性批准码。 |
| 必要共享帮助 | bootstrap 的 QueryCacheStatus / SurfaceErrorBoundary、setup 的 official-links / BrandMark、各轻量页的 DTO / query / platform port 均有运行调用；没有因为目录名带 chrome / workspace 就强删。 |
| 桌面 | `frontend\client → WorkspaceApplication / DesktopWorkspaceShell / SurfaceWorkspace`；共享 surfaces / floorplans / DAG 和依赖完全保留。 |
| Storybook | `build:storybook → .storybook/main.ts + preview.ts → FloorplanCatalogue.stories.tsx → shared floorplans/floorplans + ui/patterns`；保留为实际开发命令，prune 后真实构建通过，不进入产品 HTML/module graph。 |
| 链接兼容 | 保留 149 份 canonical fixture、轻量对象位置恢复与明确桌面交接；删除实现不撤销 HTTP / MCP / OAuth 或篡改历史地址。 |

新增 `scripts\private-web-source.test.mjs` 遍历 AST 的 import / re-export / lazy import，
从真实 HTML / 独立 PWA worker 根检查全部 Web 本地模块与 CSS，阻止新孤儿和旧完整壳再次接入。
生产 bundle owner 门禁仍覆盖实际渲染的静态 / 动态模块，不用源码检查冒充打包证据。
release evidence generator 也改为读取当前 owner 证据，不再声称私有 Web 会在 Team panorama 加载 Cytoscape。

## 4. 实际验证记录

| 命令 / 范围 | 本机结果 |
|---|---|
| `py -3.12 -m oc_app.tests.check_project_type_catalog` | 8 通过：真实 QueryController 认证、只读路由、可见性投影、版本、候选 / 缺失、403 / 503。测试无数据库 / 临时目录。 |
| Action `_declarations()` / `_catalog()` / `_language()` 定向检查 | 通过；54 项真实声明、31 Agent / 23 direct、human-only share-draft、完整 fixture 同源。未运行旧 DB 初始化版 `_served()`，不冒充完整脚本通过。 |
| `npm --prefix frontend\workspace test` | **196 / 196** 通过，含分享 / 文件 CAS / 账号清缓存 / 路由 / direct handler / 原 Work，以及 postcommit 传输 / 同预览重试 / 权威拒绝 / 完整包下载 / fence / 持久本地状态 / 只读恢复 / 显式不同目标回归。 |
| workspace / client `run typecheck`、Web `tsc -b` | 三端通过；后续两端 production build 也包含 typecheck。 |
| `npm --prefix frontend\client run build` | 通过；独立 desktop bundle 检查通过，不含 Web 入口或 source map。 |
| `npm --prefix frontend\web run build` | 通过；bundle owner 证明、PWA 和 18 页手册实际生成。 |
| `npm --prefix frontend\web run check:migration` | 25 Surfaces / 63 actions / 149 fixtures 一致。 |
| workspace / client `run lint` | 通过。 |
| Web `lint-source.mjs`、`check-architecture.mjs`、`check-css-tokens.mjs`，`oxlint vite.config.ts` | 通过；现有四处 no-control-regex warning 未扩修。 |
| `Set-Location frontend\web; node --test scripts\*.test.mjs` | 清理后 **20 / 20** 通过，含新增 2 项源图 / 依赖所有权门禁、真实手册构建和 PWA / 协议边界。 |
| 桌面组合定向 Playwright | **27 / 27** 通过：7 个原纵切、7 个 postcommit / ZIP、8 个持久回执 / 5 包 / 来源说明及 5 个原导航 / DAG / 账户边界回归；包括无 local 扩展时已应用预览只读、明确新复制仍可完成。 |
| Web 默认 `run test:ui-contract -- --workers=1` | 上一轮完整 **41 / 41** 通过，含 A/B 隔离和本地预览拒绝；本轮入口清理按影响范围跑下述 30 项。setup/link 拆分后默认集为 42 项，未把旧 41 声称为新 42 全集已跑。 |
| 清理后 `core.spec.ts mobile-independent.spec.ts sharing-light.spec.ts` | **30 / 30** 通过：149 旧链接、刷新 / Back / Forward、setup 与 link 各自 OAuth / 人工批准、轻量进展 / 问题 / 停止、四色板、附件副本与桌面交接无治理提交。 |
| 清理后 `npm --prefix frontend\web run build` | 实际 prune 4 个旧直接依赖后再次通过 TypeScript + Vite + PWA + 18 页手册；字节 / hash 与 3.1 一致，无重图模块。 |
| 清理后 `npm --prefix frontend\web run build:storybook -- --quiet` | 真实共享 floorplan 调用链通过；产物在独立 storybook-static，未把 Storybook JS 混入产品 worker / 6 个应用 chunk。 |
| `py -3.12 tools\verification\check_external_agent_core_exit.py` | 改为校验真实入口后完整通过：10 declaration / 10 composition source / 22 external-owner asset。 |
| `run audit:a11y -- --workers=1` | **27 / 27** 通过：宽浏览器 / 手机资料、工作、分享、附件、账号、拒绝页、接入、确认和新增已应用回执 / 显式复制表单 / unconfirmed / partial，无 critical / serious axe 违规。另有手机四套既有色板回归。 |
| `git diff --check` | 通过；仅 Windows CRLF 将归一 LF 的提示。 |

Python 必须使用主控恢复的锁定框架，不使用旧 cba 缓存：

```powershell
$base=(Get-Location).Path
$env:PYTHONPATH="$base\.gen\product-evolution-contexture-202b414d0318;$base\.gen\product-evolution-deps"
py -3.12 -m oc_app.tests.check_project_type_catalog
py -3.12 -c "from oc_app.tests.check_actions import _declarations, _catalog, _language; _declarations(); _catalog(); _language()"
```

可重复执行的 UI 命令：

```powershell
$env:OC_DESKTOP_PLAYWRIGHT_PORT='5487'
npm --prefix frontend\client run test:ui-contract -- navigation-sharing.spec.ts sharing-postcommit.spec.ts sharing-local-receipts.spec.ts desktop-workspace.spec.ts management-scope.spec.ts --grep "navigation-sharing|sharing-postcommit|sharing-local-receipts|one desktop sidebar|desktop category preview|three corners|account" --workers=1
$env:OC_NEXT_PLAYWRIGHT_PORT='5488'
npm --prefix frontend\web run test:ui-contract -- --workers=1
$env:OC_NEXT_PLAYWRIGHT_PORT='5489'
npm --prefix frontend\web run audit:a11y -- --workers=1
```

本轮删除清理使用的最小 UI 命令：

```powershell
Set-Location frontend\web
$env:OC_NEXT_PLAYWRIGHT_PORT='5498'
.\node_modules\.bin\playwright.cmd test --config playwright.ui-contract.config.ts core.spec.ts mobile-independent.spec.ts sharing-light.spec.ts --workers=1
```

所有 NAV 校验服务器均已停止；首轮 5467–5469、前次 5477–5479、回执阶段 5487–5489
及本次删除清理 5498 均已清理，无本包遗留服务。
本次离线 lock / prune 专用 npm 缓存只建在仓库内 `.gen\nav-web-cleanup-npm-cache`，验收后删除；
没有创建系统 TEMP / tmp 工作目录或更改全局依赖。
最初 UI 启动发现现有 manifest 声明的 Inter 缺失，才恢复
Inter / Red Hat Mono 5.3.0；随后将 csstype 对齐既有 lock 的 3.2.3，解决跨包类型版本漂移。
首轮没有新增依赖版本；本轮清理仅删除 Web 四项重复直接声明并同步 lock / prune，
没有把共享 workspace 的图 / 状态依赖删掉，也没有升级剩余版本。Web package.json 保留当前产品的 UI 验收脚本。

### 4.1 未冒充全绿的门禁

完整 `npm --prefix frontend\web run lint` 在 source / architecture / CSS token 之后，
仍被仓库既有品牌校验拦在 **`official/site/public/favicon.svg is stale`**。
该文件与品牌生成器不在本包改动中，本包没有擅自重建 official 资产或改色；
这不能记为完整 lint / release verify 已通过。CHANGE 的新 CSS token 问题经其 owner 修复后，
本包已实跑 CSS token 检查通过。

## 5. 未实现 / 明确边界 / 组合验收

- 没有新增全量“归档历史”；现有接口不足以承诺完整搜索，轻量 `done` 结果页明确有界。
- 不提供任意第三方账号连接、任意 Team 文件路径或独立 Skill 源导出；当前 Team owner 合同是
  已接纳成员及其定义闭包。没有用禁用静态卡冒充这些能力。
- 没有实现撤回 API / 按钮，也不把本地删除当撤回；UI 明确已下载 / 已导入副本不能召回。
- 轻量端不提交 Team 采纳或治理；Team 包可预览，完整接受路径在桌面。平台隐藏不代替后端权限。
- 本机浏览器 UI 使用冻结 HTTP fixture 验证交互；类型适配使用真实框架的 HTTP controller 测试。
  未从本包发出真实对外分享，没有宣称跑过 Windows / macOS 安装包真机或生产 OAuth 登录。
- 主控已告知三项 Python → 真实 Node 中心 → 另一真实 Project 实例导入验收通过；
  它们属于主控组合证据，不混入上述 NAV 独立运行计数。
- 第 2.2 节 CAS 路由已真实装配；测试机还应以真实会话 / SSE 验证绑定所有者与其他成员隔离、真实双实例收发、
  超时重试、过期、依赖冲突 / Team 同名拒绝及原生桌面功能。生产部署仍留用户 review 之后。

## 6. 后续合同增补：提交后回执故障与完整 ZIP 复核

原 ShareRecord / DraftRecord / ImportPreview 必需字段保持不变，第 7 节记录可选扩展。
新增错误投影与二进制读取：

- `CockpitApiError.details` 可选保留原 HTTP 错误 JSON，包括 `committed / retry_safe / result`；
  原四参数调用保持兼容。`committed=true` 一律不是通用传输的自动重试信号，即使
  `retry_safe=true`，也必须由知道原 preview 的人工流程判断。共享 mutation banner 同样保留“更改已发生”的事实。
- 中心已接受、私有发送回执失败：在标题和错误区显示已接受 / 回执待核对、确切 share_id /
  intent_id，冻结修改、刷新附件和再发入口，只提供核对既有发送；不生成新草稿。后来读取的
  share_id **和** intent_id 均匹配，才清除此提示。已有 `unknown` 仍走同草稿 / 原 intent 查单。
- Project / Team 已应用而回执失败：显示既有目标、领域状态及已写文件，阻止替代预览 / 再提交，
  不把 503 当作没有导入；部分变更单独说明，不能冒充全部完成。
- `team_import_accepted_publication_pending_retry_the_same_preview` + `committed=true` +
  `retry_safe=true` + Team 结果，是唯一人工继续热发布入口。组件固定最初 preview_id / digest，
  不借用刷新后的预览、不重新下载 / 预览；明确点击才重试。后续 403 / 404 / 410 等拒绝保留
  HTTP 状态码、保留先前已接受事实并禁用继续重试。手机仍不复制 Team 治理。
- 官方 disabled 是正常 status 数据；没有故意构造成网络错误。403 / 404 / 410 mailbox 拒绝
  已经在手机真实页面回归，不会转为空列表。
- `GET /v1/account/sharing/draft-package?id=...` 通过 ApiClient.bytes 走当前实例认证下载，
  与 Space 相同地复用平台 saveFile，不另建文件落盘权威。建议名固定 `oc-share-draft.zip`，
  不采用不可信附件路径。当前 revision / digest 要与下载前一致；WebCrypto 可用时验证完整 ZIP
  SHA256。读取或摘要校验期间的账号 / 连接实例 fence、权限丢失、摘要错包、并发更新均不保存。
  没有 WebCrypto 的环境明确不声称做过客户端 SHA 校验；保存取消也不声称已保存。
- 大于 1 MiB 的完整二进制下载已做单测，不沿用文本预览的截断预算；
  桌面 / 手机 UI 都实测经过共享 save port 且没有 POST / 源写入 / Send。
  既有 draft-file 有界预览和文本编辑不变。

## 7. 本实例接收状态、持久预览与现行 5 包

- `ShareRecord.local?` 保持可选，不提供时显示“本实例状态未提供”，不伪造尚未下载或没有导入。
  提供时原样投影 `state / instance_id / preview_id / result / preview_expired / package_digest?`；
  列表和详情明确是当前实例 SQL，不上传中心，不维护跨实例共享的 imported 布尔量。
- 有 `preview_id` 时通过 `GET /v1/account/sharing/import/preview?id=...` 恢复本地预览，
  不自动 POST 或重下载。item / mailbox 重新打开 stale=0，Account owner 事件与 mutation 继续
  失效这些 query。403 / 404 / 410 读取拒绝明确显示，不降级成新预览。
- 已应用预览的 `result` 及同 ID 的 local 结果均作为只读回执；即使旧 plan 声称可提交也阻断。
  `imported` 可开既有项目，`partial` / `unconfirmed` 强调核对，失败不意味着没有改动。
  预览到期不会撤销已导入内容；未应用的过期预览只可人工按**原目标**重建，不能悄悄选后缀新复制。
- 默认再次 POST 同 share 沿用已有回执。明确第二份 Project 必须先看到既有结果，再选择新复制、
  填非空且不同的 target_slug，人工预览 / 提交。记录原目标，不因新 preview 更新 local 而借用新目标。
  unconfirmed、原预览读取被拒绝、提交后回执待核对时不提供新复制，避免丢失已发生更改的事实。
  无可选 local 扩展但已应用预览带结果时，这条明确复制路径也已实测。
- 当前目录三通用包 `oc-project-coach` / `evidence-reviewer` / `context-librarian`，
  加 Codex 专用 `oc-codex-execution` 与 Claude Code 专用 `oc-claude-research`。
  多词查询与 harness 可组合；兼容是声明，不声称各模型 / Agent 都已实测。
  captured 成员来源文案改为“你添加的成员 / 内容”，包含市场与分享原生导入，不再写死“你批准的草案”。

增补没有触碰主控认领的 root README、official 隐私页、P-0001、20-modules、
collaboration 文档或 backend 组合热点；更新 NAV 前端说明、手册 01 / 04 / 12、所属 Action 声明 / 测试及本报告。
本次删除另同步 workspace README 的旧壳描述及外部 Agent 退出校验的真实入口文件清单；
没有删改共享桌面实现。当前 bundle owner 证明、两个真实构建及定向回归均在 prune 后验证。
本包没有数据库迁移；草稿 / 包 / 官方存储迁移由各后端 owner 交接。
最终提交、统一生成物、品牌资产基线处理和部署由主控合并执行；本报告更新完毕停止 NAV 开发。
