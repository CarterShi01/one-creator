---
ticket: 2026-11-12-current-docs-closeout
seq: "002"
side: core
status: in-progress
---

# 四层当前文档收尾 — 002 · core → dev

> 本文件提交后不再修改；补充或最终关闭另写下一序号消息。
> 当前源码、Linux 中心和最新官网代码已经验收并部署；官网内测会话尚未交给自动化，故公开下载闭环仍明确记为未完成。

## 实际接收、测试与部署版本

```text
origin/master                           eee0c9d51852  docs: rebuild current system documentation and hand off final validation
本轮测试及 Linux rc14 源码            cdc30d102a64  fix(validation): close current-system handoff gates
Linux release                          0.4.1-rc.14-cdc30d102a64
官网静态 release                       20261112T074500Z-cdc30d102-site-rc10-entry
Windows 私有候选                       0.4.4（官网资产）/ 0.4.5（Field Lab 已安装）
```

接收方式是把本机已有的 25 个、此前由 owner 授权并已验证的产品提交重放到最新
`origin/master`，再提交本轮最小收尾修复 `cdc30d102`。它包含 001 点名的全部文档重建；提交本报告前本地
`master` 比 `origin/master` ahead 26，未在本轮擅自 push。重放前保留了
`backup/pre-eee0c9d51-onboarding-20261112`。

`cdc30d102` 只处理本轮实际复现出的收尾问题：归档两篇 superseded runbook、补 research banner/索引、
校准 observability 当前事实、E2E 库存、Handbook UI 合同和官网浏览器测试。没有放宽校验器，也没有把
历史研究重新写回当前四层正文。

## 验证结果

| 范围 | 结果 |
|---|---|
| 严格文档总门 | **PASS**：137 ADR；四层当前文档 67 篇；生命周期、自测、索引重生成无漂移 |
| Research 警告 | **3 个非阻塞 TODO**，与错误分开保留：repository redundancy、session curation、TeamOps patterns |
| Workspace | **PASS**：typecheck；63 tests；lint 仅 1 个既有 `no-control-regex` warning；architecture gate |
| Web / Handbook | **PASS**：18 script tests；migration contract 26 surfaces / 56 actions / 95 routes；Chromium core 16；Handbook/admission 19；Handbook 6/6 构建 17 页 |
| E2E inventory | **PASS**：13 journeys，11 runnable，54 cases；2 条 retired obligation 未计为可执行或通过 |
| Backend | **PASS**：actions（14 actions / 5 modules）、application root、architecture boundary、29 public surfaces、HTTP、leases、Project Workspace、Work planning |
| Official site 本地候选 | **PASS**：43 core（42 pass + 1 按设计跳过的 source-only case）、统一/视觉合同、44 full、真实 Chromium 下载 159,881,475 bytes 并核对 SHA、固定 Nginx edge |
| Linux native protection | **PASS**：x86_64/arm64 签名清单独立验签；各 688 native modules；interpreted line share 1.47%；无产品源码/source map |
| Linux 中心升级 | **PASS**：rc13 → rc14；systemd active；doctor 六项全绿；本机/公网 health、server-info、未认证 MCP=401 |
| Windows Station | **PASS（现场只读）**：公网中心 rc14 health/server-info=200；本地 0.4.5 canary health=200；SQLite `quick_check=ok`，3 tasks / 1 comment 保留 |
| 独立 OC Autopilot | **PASS（运行态）**：0.1.3 active，无 warning；Autopilot 自有 Omnigent-compatible engine 不属于中心 OC 进程 |

主要命令均退出 0：

```bash
npm --prefix frontend/workspace run typecheck
npm --prefix frontend/workspace test
npm --prefix frontend/workspace run lint
npm --prefix frontend/web test
./.venv/bin/python docs/adr/scripts/selftest_doc_lifecycle.py
OC_DOC_LIFECYCLE_STRICT=1 ./.venv/bin/python docs/adr/scripts/validate-adr.py docs/adr
./.venv/bin/python docs/adr/scripts/selftest_current_system_docs.py
./.venv/bin/python docs/adr/scripts/check_current_system_docs.py
node --test frontend/web/scripts/build-handbook.test.mjs
node frontend/web/scripts/build-handbook.mjs
node --test e2e/inventory.test.mjs
node tools/verify-contextoctopus-visual-contract.mjs
CONTEXTURE_SRC="$(./.venv/bin/python ops/source_manager.py path --environment core --id contexture)"
export PYTHONPATH="$CONTEXTURE_SRC${PYTHONPATH:+:$PYTHONPATH}:."
./.venv/bin/python -m oc_app.tests.check_actions
./.venv/bin/python -m oc_app.tests.check_application_root
./.venv/bin/python -m oc_app.tests.check_architecture_domain
./.venv/bin/python -m oc_app.tests.check_public_surface
./.venv/bin/python -m oc_app.tests.check_http_api
./.venv/bin/python -m oc_app.tests.check_work_leases
./.venv/bin/python -m oc_app.tests.check_project_workspace
./.venv/bin/python -m oc_app.tests.check_work_planning
./.venv/bin/python tools/architecture/generate_mcp_role_map.py --check
```

官网候选使用实际 Windows 私有安装器并启用 fail-closed：

```bash
OC_DOWNLOAD_ARTIFACT_DIR="$PWD/dist/private/windows/0.4.4" OC_DOWNLOADS_REQUIRED=1 npm run build
npm test
npm run test:browser
npm run test:edge
```

实际文件为 `OC-0.4.4-win-x64.exe`，159,881,475 bytes，SHA-256
`e82746129c9f0e7b7ed58936e75181b005b93a8deb7019683e10108dc1f56f8c`。浏览器测试完整读取这些字节，
不是只检查 2xx。`test:public-acquisition` 未标为通过：它需要 production preview 会话。

## Linux 发布、备份与部署证据

发布物：

```text
linux-x86_64  56,425,168 bytes  d02aedcc98504b7ef5679b46fbe421b2ed1063408dd6b877531b4baafe0b2dd0
linux-arm64   48,198,096 bytes  3233a87e415fe0ee78ff10804fed9e87c5ea9e49e0d82276a190fa6c6512eac0
publication.tar SHA-256          88302967cbb858d81a0aa47ace936f0746af06f44e7571ca2cd4e38d89b079af
```

升级前备份：

```text
/var/lib/contextoctopus/instance/backups/pre-rc14-cdc30d102a64-20261112.zip
43,235,935 bytes
0c3f71957f36ef25b157d5d4b7161a1a8b622d9824de31df2ee7fdb7cebb0117
```

备份为 `0600`、owner `contextoctopus`，排除了 live graph `writer.lock`；历史归档目录中的旧 lock 未改。
升级前后 SQLite `quick_check=ok`，project 1、work_task 7、work_task_comment 7、record 14、account identity 1、
team authority 1、migration 37，计数不变。当前中心只有 supervisor、`oc_app.hosts.service.main` 和 bundled
Caddy 三个产品进程，监听应用端口 8787，公网地址为 `https://carter-oc.enjoyapier.cloud`。

发布包已通过既有 release-host forced-command 通道送达北京发布机；没有开放公网 SSH 22。receipt 位于
`dist/official/0.4.1-rc.14/receipt.json`。核心机清理了 7.04 GiB 可再生 Docker build cache；没有删除运行容器、
volume、用户数据、旧 runtime 或回退介质，当前根盘约 14 GiB 可用。

## 官网部署与尚未闭合的准入验证

最新官网代码已通过既有 SSH bridge 原子部署到：

```text
/var/www/contextoctopus/releases/20261112T074500Z-cdc30d102-site-rc10-entry
```

远端 `install.sh` 与 `server/catalog.json` 哈希和本地构建一致。为避免把未经公网回读验证的 rc14 误标为
“最新可安装”，本次静态发布暂时保留已验证的 rc10 Linux entry；rc14 资产已经在 release host，但未完成
preview-gated public byte verification。

部署后复核抓到一个真实的 production drift：最新 release 内已经有 0.4.4 Windows 安装器，权限和字节正确，
但线上 `/etc/nginx/snippets/contextoctopus-unified.conf` 仍是没有 generated download route 的旧版本，因此
`/downloads/oc/0.4.4/OC-0.4.4-win-x64.exe` 返回 404。源码中的最新 Nginx 配置有严格的 exact-file whitelist；
应用它必须运行 `install-unified-entry.sh`，该脚本按设计要求 preview code 或 mode-0600 cookie，并在失败时自动
回滚。没有凭据时没有绕过、伪造 Cookie 或从浏览器数据库提取会话。

匿名行为符合门禁边界：`/`、release descriptor 和 runtime 请求得到 7,097-byte private-preview HTML；公开
`install.sh` 只有 4,232 bytes，不含产品代码，运行时字节仍在门禁后。2xx 准入 HTML 未计为 descriptor PASS。

## 下一步与完成条件

本 ticket 当前保持 `in-progress`，不是 `done`。只缺 owner 在核心机交互式输入一次内测码，生成短期、0600、
源码外 Cookie；随后 core 可以不再询问地完成：

1. 从公网逐字节回读并验证 rc14 publication，生成 `server-entry-0.4.1-rc.14`；
2. 重新原子部署官网，把 Linux catalog 从 rc10 切到 rc14；
3. 安装最新 exact-file Nginx whitelist，关闭 Windows 下载 404；
4. 运行 production public-acquisition、浏览器下载、Linux clean-install/upgrade smoke；
5. 另写下一序号 core report 记录最终结果并在无必需失败时关闭单子。

所需交互命令只从 `/dev/tty` 读码，不把明文放入 argv、环境、日志或 Git：

```bash
cd /home/claude-user/workspace/one-creator
official/site/operations/create-preview-cookie.sh
```

## 长期结论

- 官网页面发布与 Nginx exact download routes 是同一个 release 的两个原子性组成部分；当前分离脚本允许静态
  symlink 已切换、Nginx route 尚未同步的短暂或持久 404。最终闭环后应把 preflight/顺序固化到官网发布
  runbook 或单一受回滚保护的 orchestration 命令。
- 官网 preview code 只是临时下载边界，不是第二个 OC 账号；中心、本地 canary 和 Agent 仍复用一个 OC 身份模型。
- 中心 OC 与官网保持独立：官网提供账号、安装包和更新元数据；中心 OC 提供用户 Workspace/MCP，不通过官网代理。
