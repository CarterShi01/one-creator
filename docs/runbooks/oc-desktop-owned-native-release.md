# 自有原生构建机到官网的桌面发行

状态：operator-owned 路径已实现并完成本地合同验证；真实 Windows/macOS
签名身份、三台原生构建机和首次正式候选仍待提供。

本 runbook 是 Windows/macOS 正式发行的非 GitHub 依赖路径。最终用户只从
`https://oc.enjoyapier.cloud` 下载；源码托管、GitHub Actions 和 GitHub artifact
均不是构建、签名、交接、发布、安装或更新所必需的组件。

## 固定拓扑

```text
获批 master source SHA + 官网 Personal release 坐标
                  |
       +----------+----------+
       |          |          |
 Windows x64   Mac x64   Mac arm64       三台受控、一次性原生构建环境
 Authenticode  Developer ID + notarization
       |          |          |
       +----- source-bound handoff ------+
                  |
        当前 Linux 发行/部署机器
      复核三个 handoff -> 组装官网候选
                  |
       oc.enjoyapier.cloud 固定版本文件
                  |
      Windows/macOS 浏览器下载与实机验收
```

Windows 证书和 Apple 身份只存在于对应原生构建机的系统密钥设施或构建进程。
它们不得进入仓库、Linux 发行机、官网文件、交接包或 GitHub secret。Linux
发行机接收的只有三个已签名原生文件和无密钥验证回执。

## 1. Linux 发行机批准一次构建

记录同一个完整 `master` SHA、桌面版本、不可变 Personal release URL、installer
OCI digest、installer 版本、官网 origin 和一条 release note。三个原生构建机必须
逐字使用同一组值。`OC_DESKTOP_BUILD_ID` 是发行者分配的正整数，例如
`2026110901`；它不是 GitHub run ID。

当前 rc.7 坐标为：

```text
Personal version: 0.2.2-rc.7
Release ID: 0.2.2-rc.7-a1ab80b08dd6
Release URL: https://oc.enjoyapier.cloud/releases/personal/0.2.2-rc.7/contextoctopus-personal-0.2.2-rc.7.tar.gz
Installer: oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:42e2c2576dae0c76b0624146068be618048ed4bb5e10da29459645bffc22a8f9
Manifest: sha256:a1ab80b08dd6054e80af26ba958b1fdaab0c1381c6f8760e20d67b1b6025ee28
```

## 2. 每台原生构建机的共同门禁

使用新建的受控 checkout，切到获批 SHA；在安装 npm/Python 依赖前设置：

```text
OC_DESKTOP_RELEASE_AUTHORITY=operator-owned
OC_DESKTOP_SOURCE_REF=refs/heads/master
OC_DESKTOP_SOURCE_SHA=<approved-40-character-sha>
OC_DESKTOP_EPHEMERAL_BUILD=YES
OC_CANDIDATE_VERSION=<frontend/client/host/package.json version>
OC_CANDIDATE_RELEASE_NOTE=<approved note>
OC_DESKTOP_PERSONAL_RELEASE_URL=<immutable official URL>
OC_DESKTOP_PERSONAL_INSTALLER_IMAGE=<official exact digest>
OC_DESKTOP_PERSONAL_INSTALLER_VERSION=<Personal version>
OC_DESKTOP_OFFICIAL_HOME=https://oc.enjoyapier.cloud
OC_DESKTOP_PUBLIC_ORIGIN=https://oc.enjoyapier.cloud/
OC_DESKTOP_RELEASE=1
OC_DESKTOP_LIFECYCLE_CI=ephemeral-only
CI=true
```

各 lane 再设置自己的 `OC_DESKTOP_RELEASE_TARGET`：`windows:x64`、`macos:x64`
或 `macos:arm64`。Windows 进程加载 `CSC_LINK`、`CSC_KEY_PASSWORD`；两条 Mac
lane 加载 `CSC_LINK`、`CSC_KEY_PASSWORD`、`APPLE_ID`、
`APPLE_APP_SPECIFIC_PASSWORD`、`APPLE_TEAM_ID`。不要把真实值写进脚本或日志。

先执行真实 source 门：

```text
node frontend/client/host/scripts/check-owned-release-source.cjs
node frontend/client/host/scripts/check-release-request.cjs
node frontend/client/host/scripts/check-release-environment.cjs
```

它拒绝脏 worktree、非获批 SHA、feature branch、非一次性机器、版本分裂、可变
URL/tag、缺少签名身份和错误 CPU/OS。通过后才恢复锁定依赖并执行：

```text
python -m pip install --no-cache-dir -r desktop/requirements-build.txt
npm ci --prefix frontend/client/host --no-audit --no-fund
npm ci --prefix frontend/workspace --no-audit --no-fund
npm ci --prefix cockpit/desktop --no-audit --no-fund
node frontend/client/host/scripts/prepare-release-inputs.cjs
python -X utf8 desktop/verify_personal_release.py
npm --prefix cockpit/desktop run build
npm --prefix cockpit/desktop run lint
npm --prefix frontend/client/host test
npm --prefix frontend/client/host run test:ui
npm --prefix frontend/client/host run test:workspace
npm --prefix frontend/client/host run dist
npm --prefix frontend/client/host run dist:check
npm --prefix frontend/client/host run test:packaged
npm --prefix frontend/client/host run verify:release-artifact
```

给 `OC_DESKTOP_OWNED_EXPORT_DIR` 一个不存在的绝对目录，再执行：

```text
npm --prefix frontend/client/host run export:owned-release
```

每个目录恰好包含一个平台文件、`handoff.json`、原生签名验证回执、Personal 输入
回执和 Personal 签名验证回执。脚本重新计算文件 hash，并把它绑定到 source SHA；
存在的目标目录、额外文件、软链接、hardlink、回执/字节不一致均失败。

## 3. 私有交接与 Linux 导入

Windows-first 阶段只把 Windows 目录放到 Linux 发行机的一个新目录：

```text
handoffs/
  windows-x64/
```

不要把交接包上传为公开构建工件。设置以下值，其中 artifact 目录和 receipt 文件都
必须不存在：

```text
OC_DESKTOP_OWNED_HANDOFF_ROOT=<absolute handoffs directory>
OC_DESKTOP_OWNED_ARTIFACT_DIR=<absolute new artifact directory>
OC_DESKTOP_OWNED_IMPORT_RECEIPT=<absolute new receipt.json>
OC_DESKTOP_SOURCE_SHA=<the same approved SHA>
OC_CANDIDATE_VERSION=<desktop version>
OC_DESKTOP_CANDIDATE_SCOPE=windows-first
```

执行：

```text
npm --prefix official/site run import:owned-native
```

导入器逐字节复核 Windows artifact、原生验证回执和 source/version/target 身份，要求
目标集合恰好是 Windows x64。Linux 不能代替原生 OS 验签；导入回执证明 custody，
后续 Windows acquisition gate 会再次使用 Authenticode 验证实际下载字节。恢复 Mac
工作时必须显式改为 `all-desktop`，届时才重新要求两个 Mac 目录及其原生验证回执。

## 4. Linux 组装并发布到官网

用 `OC_DESKTOP_OWNED_ARTIFACT_DIR` 作为唯一 artifact 输入运行
`official/site/scripts/assemble-release-candidate.mjs`，然后以同一个已验证 Linux server entry
构建官网。必须运行 website verify、browser、edge、candidate seal 和 staging/browser
acquisition gates；不得手工改 `downloads/release.json` 或 catalog。

operator-owned seal 使用：

```text
OC_DESKTOP_RELEASE_AUTHORITY=operator-owned
OC_DESKTOP_SOURCE_REF=refs/heads/master
OC_DESKTOP_SOURCE_SHA=<approved SHA>
OC_DESKTOP_BUILD_ID=<operator build ID>
OC_DESKTOP_SEAL_RELEASE_CANDIDATE=1
OC_DESKTOP_CANDIDATE_PUBLIC_ORIGIN=https://oc.enjoyapier.cloud/
```

`npm --prefix official/site run seal:release-candidate` 会使用这些自有坐标；不读取
`GITHUB_SHA` 或 `GITHUB_RUN_ID`。正式 cutover 仍走当前受限 private publisher bridge，
官网固定版本 URL、hash、缓存策略和回滚回执保持不变。

## 5. 完成标准

同一 source SHA 和 Windows artifact hash 必须贯穿：native handoff、Linux import、website
descriptor、staging 下载、生产下载和真实 Windows 客户端。客户端从官网浏览器下载后完成
OS 签名/安全检查、安装、打开 OC、选择“连接已有 OC”、连接
`https://mcp.enjoyapier.cloud`、用同一个 OC Account 登录、访问 Workspace、
重启恢复和卸载数据边界。缺任何一条都不能把 Windows/macOS 标记为 available 或 GA。
