---
ticket: 2026-11-12-current-docs-closeout
seq: "001"
side: dev
---

# 四层当前文档收尾 — 001 · dev → 测试部署机

用户安排：由测试部署机接手剩余验证与收尾，本开发机不继续扩修、不部署。
**文档重建已完成，不代表全仓验收已通过。** 本文件是交接快照，不是当前产品事实的权威来源。

## 1. 版本与交付前提

| 项目 | 实际状态 |
|---|---|
| 原始源码审计基线 | `a26e4ea299aa20cfcf3d839b4e4545e3c9d489f4` |
| 写交接单时 HEAD / origin/master | `703398af2135c9f55ff6995074ff51c87915a105` |
| 两者之间的并行提交 | `docs(frontend): client-first frontend direction and client action log` |
| 本次四层文档及配套修改 | 用户已授权单独提交并推送 master；须以实际包含本单和重建差异的提交为接收基线 |
| 其它在途修改 | 存在非本任务的客户端、诊断、平台桥等修改；不得混入、覆盖或回退 |

**测试机须拉取实际包含本单及本批文档重建的提交。** 收尾前确认全部文档与新增文件已接收，并记录实际
SHA、工作树差异和候选产物摘要。不要把上述两个前置 SHA 单独当成“已经包含本次重建”的证明。
本次提交/推送授权只覆盖文档及其配套，不包括其它在途修改，也不授权开发机部署。

应随本次文档一起接收：

- 根 [README](../../../README.md)、[文档入口](../../README.md)；
- [Product](../../product/README.md)、[Handbook](../../handbook/README.md)、[Design](../../design/README.md)；
- `docs/adr/scripts/` 中本次索引、生命周期与四层检查器改动，以及 `.github/workflows/adr-validate.yml`；
- `tools/architecture/generate_mcp_role_map.py`；
- Handbook 构建器及测试、帮助映射和对应导航/UI 合同测试：
  `frontend/web/scripts/build-handbook.mjs`、`build-handbook.test.mjs`、
  `frontend/web/ui-contract/handbook-admission.spec.ts`、`public-release.spec.ts`、
  `frontend/workspace/src/app/handbook.ts`、`frontend/workspace/tests/app/navigation.test.mjs`；
- 本交接单及手册产品评审页的删除。

以上是交付边界，不是可以直接 `git add .` 的指令。先核对实际 diff，保护别人的并行改动。

## 2. 已完成的工作与证据

- 四层链接、标题锚点和 Product → Handbook → Design 能力映射：67 篇通过。
- Design：44 篇章节校准；Handbook：16 篇使用章节及索引，构建出17页；Product 从无到有建立当前说明。
- 生命周期红绿例39项、四层检查器11项通过。
- Handbook 构建测试6项、Workspace 合同36项、前端边界9项、Chromium 帮助/认证夹具合同3项通过。
- 从锁定 Contexture 源码真实编译应用，HTTP、动作、租约、Workspace 等合同及双 MCP 图谱检查通过。
- Design / 补充索引重复生成无漂移；`git diff --check` 通过。
- 未运行真实生产用户全链路；公开浏览器套件只枚举了2项，不算执行通过。

这些是上一轮执行结果。接收后的代码、依赖与环境可能不同，收尾必须重新验证，不能直接复制为本机通过记录。

## 3. 请接手的未闭合项

### A. 先收口文档总门

严格文档校验仍有3项原有错误：

1. [研究归档](../../research/oc-desktop-acquisition-test-lab-2026-11-07.md)缺去锚定 banner。
2. [发布 runbook](../../cockpit-one-command-release.md)以 superseded 状态滞留顶层。
3. [网关 runbook](../../tunnel-gateway-deployment-runbook.md)同上。

按现有生命周期规则处理归档/退役及入链，同步索引；不把历史重新写回四层当前正文，不改不可变 ADR，
不放宽校验器来取得绿色。另有3项 Research TODO 非阻塞警告，必须在报告中与错误分开。

### B. 验证并处理当前测试失败

| 项目 | 已观察到的失败 | 收尾要求 |
|---|---|---|
| E2E 库存 | 测试断言总数12，当前 manifest 为13：11条可执行、2条退役义务 | 核对 manifest 与执行集合后修正漂移；退役义务不能计为可执行或通过 |
| 前端类型检查 | `tsc -b` exit 2；输出510行，包含 bootstrap 中 CSS 副作用导入的 TS2882 | 先复现并定位；510行不等于510个独立错误；不能仅因帮助文件无诊断就宣称全量通过 |
| 品牌合同 | `official/site/public/favicon.svg is stale` | 对照现有生成源和检查器处理，不手改成与生成源不一致的资产 |
| Work planning | Windows 两次在 SQLite 清理时遇到文件占用 | 区分业务断言与资源释放；不得吞异常、强杀其它进程或用 Linux 通过替代 Windows 清理验证 |

其它客户端/诊断/平台桥代码不是本次文档任务所改。先确认归属，再做最小修复；不能批量回退。
确有需要开发侧处理的阻塞，按协议回报 `needs-dev`，不要把失败改名为通过。

### C. 发布、安装及现场可用性

匿名只读探测基址为 `https://oc.enjoyapier.cloud`，已观察到：

- `/#downloads` 返回 Private preview 准入页。
- `/downloads/catalog.json`、`/server/catalog.json` 返回 HTTP 200，但内容是 HTML，不是 JSON。
- `/install.sh` 公开可读，指向 Linux `0.4.1-rc.10`，下载前要求内测授权。
- 对应 native descriptor、签名和归档请求返回准入 HTML，不能视为产物获取或验签通过。
- 源码所列 Windows `0.2.1` 文件路径 HEAD 返回404；这不能推出所有其它 Windows 版本都不可用。

在测试部署机已有授权范围内，用真实候选环境验证 descriptor/schema、签名、平台、摘要、归档内容、
安装/更新、启动、登录、关键用户旅程，以及必要的备份恢复。**2xx、页面可达或脚本可读都不是完成标准。**

私有预览门禁本身可以是合法产品状态。收尾目标是文档与真实准入行为一致，不是解除门禁、强行公开产物，
或绕过授权。凭据缺失则明确记录阻塞，不能伪造验收；本交接不额外授权覆盖生产、删除数据或不可逆变更。
恢复演练使用隔离实例和本次拥有的数据，不直接覆盖真实用户状态。

还需留意源码中的配置矛盾：core Compose 声明 `OC_CONTENT_PROVIDER=openviking`，当前 Storage content
factory 只接受 local；不要未经验证就宣称该 Compose 组合可以启动。原生安装与开发 Compose 是不同配置。

## 4. 可直接执行的验证入口

以下 Bash 命令从仓根运行，`python` 指测试机已准备好的 Python 3.12+ 依赖环境，不是系统任意旧解释器。
Windows 使用对应 `py -3.12` / PowerShell 命令；不要复制开发机绝对路径或缓存。
先检查工作树并锁定候选；未确认交付前不要在别人的脏树中自动 pull、stash、reset 或覆盖。

```bash
git status --short --branch
git rev-parse HEAD

python docs/adr/scripts/selftest_doc_lifecycle.py
OC_DOC_LIFECYCLE_STRICT=1 python docs/adr/scripts/validate-adr.py docs/adr
python docs/adr/scripts/selftest_current_system_docs.py
python docs/adr/scripts/check_current_system_docs.py
python docs/adr/scripts/check_newcomer_acceptance.py docs/design

node --test frontend/web/scripts/build-handbook.test.mjs
node frontend/web/scripts/build-handbook.mjs
node --test e2e/inventory.test.mjs
node tools/verify-contextoctopus-visual-contract.mjs

(
  cd frontend/web
  node node_modules/typescript/bin/tsc -b
  node node_modules/@playwright/test/cli.js test \
    --config playwright.ui-contract.config.ts handbook-admission --workers=1
)
git diff --check
```

不要用未物化的旧 `vendor/contexture` 或开发机全局包冒充锁定源码。上轮缺依赖后按现有 source manager
恢复了正确源码，未修改 source lock；本机应按相同合同准备：

```bash
python ops/source_manager.py prepare --environment core --id contexture
CONTEXTURE_SRC="$(python ops/source_manager.py path --environment core --id contexture)"
export PYTHONPATH="$CONTEXTURE_SRC${PYTHONPATH:+:$PYTHONPATH}:."

python -m oc_app.tests.check_actions
python -m oc_app.tests.check_application_root
python -m oc_app.tests.check_architecture_domain
python -m oc_app.tests.check_public_surface
python -m oc_app.tests.check_http_api
python -m oc_app.tests.check_work_leases
python -m oc_app.tests.check_project_workspace
python -m oc_app.tests.check_work_planning
python tools/architecture/generate_mcp_role_map.py --check
```

仅在实际命令报缺依赖后按仓库依赖合同恢复；不要修改 manifest、锁或业务代码迁就错误依赖。
图谱必须从真实应用编译检查，不能仅将既有 JSON 再渲染成 Markdown 作为替代证据。

重新生成 `gen-design-index.py docs/design` 与 `gen-design-index.py --ops docs`，比较生成前后内容应一致；
接收时尚未提交的文档差异不等于生成漂移。`check_newcomer_acceptance.py` 未配置模型时只验证问题可组装，
不能报告为零上下文语义审阅已通过。

## 5. 收尾时必须保持的事实边界

- Project 的创建交给 Agent；不能编造当前页面没有的新建文本旅程。
- Work 后端是 manual / automatic 两种模式；界面三选项不等于三个后端 mode，也不证明 worker 已启动。
- OC App 不驱动供应商会话；独立可选 Autopilot 可以驱动本机会话与 schedules，二者不能混称。
- Task Context 归 Work，可独立于 Project；默认物理路径确有两层 `content`。
- Architecture MCP 有独立实现，但不是默认原生包中完整可运行的服务。
- 原生备份未加密、含机器秘密、默认同盘，且不是全部文件与 DB 的全局原子快照。

这些结论的当前解释在四层文档及代码，不以本交接单取代它们。若接收代码改变了行为，要同步正确层，
不能为符合旧交接而修改产品事实。

## 6. 成功、阻塞与回报

完成后在同一 ticket 新建下一序号 `002-core-report.md`，不改已交付的本文件。
按 [handoff 协议](../README.md)记录：

1. 实际收到、测试及部署的 SHA / 产物摘要，环境与平台，是否包含全部文档修改。
2. 每条命令及退出码，区分通过、失败、未执行、环境阻塞；失败只贴脱敏最小片段，不贴秘密或整份日志。
3. 文档总门是否全绿，手册及帮助链接是否来自候选发布物，而不只是源码构建。
4. 本次修复了哪些遗留项；哪些仍需开发侧处理；没有授权的现场不能标为已验收。
5. 已授权的安装、恢复与 Agent 用户旅程证据，以及测试资源是否已按归属清理。
6. 如果行为或可用性结论变化，更新对应 README / Product / Handbook / Design 和生成物。

只有完成约定收尾、无未解释的必需失败时才报 `status: done`；仍有阻塞则写 `needs-dev` 或 `in-progress`。
这批文档已重建完成与整个系统已验收完成，必须继续分别表述。
