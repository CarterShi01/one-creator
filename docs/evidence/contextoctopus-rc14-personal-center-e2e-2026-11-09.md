# ContextOctopus rc14 个人中心部署与 Onboarding 验收

状态：Linux 个人中心、官网/中心分离、发布/回滚/备份、Contexture managed runtime、Web 与
Client UI 合同已通过；Owner 认领停在账号本人 Google 验证；正式 Windows/macOS 下载停在原生签名身份。

日期：2026-11-09

## 1. 固定版本与产品边界

- 当前仓库与远端 `master`：`188eb2f624f05e53651eb7cf7b8130e5f0c72286`。
- 当前个人中心：`0.2.2-rc.14-645c7f699b09`，发布源码 revision
  `e08f76c1c7a9ccb6eab56129f5376775b52f6a5b`。
- 官网：`https://oc.enjoyapier.cloud`，只承担产品介绍、Account、下载、Linux server catalog
  和官方身份交接。
- 当前用户的个人中心：`https://carter-oc.enjoyapier.cloud`；Workbench：
  `https://carter-studio.enjoyapier.cloud`。它们不经过官网反代。
- 对最终用户公开的 acquisition 只使用官网与官方 registry；本次没有把 GHCR/GitHub 变成客户下载依赖。

## 2. 运行与生命周期验收

当前 Compose 恰好八个产品服务，均为 `running/healthy`：

1. edge
2. oc-app
3. kanboard
4. omnigent-postgres
5. omnigent-server
6. prefect-postgres
7. prefect-server
8. work-automation

Panel、Hermes、OpenViking 的运行容器均为 0；机器上也没有 Hermes/OpenViking 镜像。
OpenViking 没有进入此 5 GiB 最小版发布。独立 direct ingress 只负责本机两个个人域名的 HTTPS。

真实 lifecycle 结果：

- rc13 回滚到含 Panel 的 rc9 成功，旧 release model 得到兼容验证；
- rc9 再更新到无 Panel 的 rc14 成功；
- rc14 全栈 restart 后八服务重新健康；
- public Personal 包、installer、七个 OCI image digest 与官网 server catalog 均通过匿名精确获取；
- rc14 一致性快照 `6e10489521004f3d81066835fdff18a9` 已验证，覆盖八服务数据、配置和实例身份，
  9,304 个文件，服务自动恢复；
- 构建缓存受控清理后磁盘占用从 90% 降到 86%，未删除当前或 rc9 回滚所需镜像。

## 3. 官网、身份与跨机网络

官网根路径、`/account`、`/privacy.html`、Linux `install.sh` 和 server catalog 已由新版官网接管；
旧 `/desktop-auth` 以 308 退役到 `/account`，带 Cockpit query 的旧深链接仍进入产品 UI。
`/api/home` 未登录时返回官方 session 边界和 `/api/auth/start?return_to=%2Faccount`。

切换时发现并修复了 `official/site/operations/install-unified-entry.sh` 的真实发布缺陷：本地源文件
basename 使用点号，远端稳定 handoff 路径使用连字符，原脚本上传到目录后仍读取旧 handoff 文件。
修复后显式复制到消费路径，并把 Nginx reload 后的公网冒烟改为 30 秒内等待一次完整一致观测。
修复提交为 `188eb2f6`，线上 snippet 与仓库源文件 SHA-256 完全一致。

Windows VPS 的独立网络验收结果：

- 官网首页与 Account 均为 200；
- 个人中心 health、Cockpit 与 Workbench 均为 200；
- Windows 系统接受两个个人域名的 TLS 证书链；
- 官网与个人中心解析到不同主机，证明个人中心不是官网后面的特殊转发；
- 浏览器已从官网 Account 进入 WorkOS，再进入既有 Google 账号的密码页。

最后一项 Owner claim 必须由账号本人完成 Google 密码/二次验证。Agent 不读取、猜测、保存或绕过该凭证。
验证完成后应生成新的短期 claim，完成签名认领，再执行 `claim-status --apply`、
`activation-refresh --apply`，并验证连接合同从 `owner_setup=required` 变为可登录。

## 4. Contexture 2 与前端重构采用证据

- OC source lock 与 `vendor/contexture` checkout 同为
  `d00b451e0ee16d325a0a4b0a3943209cfa42344f`；运行容器从
  `/opt/contextoctopus/contexture` 加载该源码。
- 在线 managed graph store 已有 70 条 journal record、0 quarantine。
- 从 rc14 一致性快照提取的只读副本，在相同 rc14 oc-app image 中运行 `graph_admin doctor` 返回
  `code=ok`、`storage_verified=true`。
- work-automation 通过内部服务凭证读取 39 个 managed Profile；39 个均为带 revision 的 `ctxg:` reference。
- 公共 `/v1/server-info` 正确宣布 rc14、官网 origin、个人中心 origin、Workbench URL 和 SSO；
  未认领 `/v1/me` 保持 `authed=false/login_required=true`，登录只重定向到官网 identity handoff。

本机当前 master 的独立复跑：

| 验收 | 结果 |
|---|---:|
| Web UI contract | 85 / 85 |
| Web axe a11y contract | 51 / 51 |
| Client UI contract | 49 / 49 |
| Client host/unit contract | 49 / 49 |
| OC single facade startup | 通过 |
| OC runtime HTTP auth/principal/surface ceiling | 通过 |
| Website unit/unified/isolated edge | 通过 |
| Personal deployment/lifecycle/public OCI/snapshot/client transport | 通过 |

## 5. 尚未伪装为完成的原生下载缺口

官网 `downloads/catalog.json` 对 Windows x64、Mac x64、Mac arm64 三项均诚实返回
`available=false`、`artifact-missing`。Windows VPS 没有已安装 OC，也没有 Authenticode
代码签名证书/私钥或 release 环境；当前也没有两台 Mac 原生构建机与 Apple Developer ID/notarization
身份。因此不能按成熟产品标准生成并发布三个正式安装包。

不得用 Linux 伪造原生验签，也不得把 unsigned 临时包改成 available。后续必须按
`docs/runbooks/oc-desktop-owned-native-release.md` 提供三台受控原生 lane 和各自系统密钥身份，输出同一
master/source-bound handoff，由 Linux 发行机复核并发布到官网，再分别完成浏览器下载、OS 安全检查、安装、
连接当前个人中心、重启恢复和卸载数据边界验收。

## 6. 下一步唯一顺序

1. Founder 在当前 Windows Chrome 完成 Google 密码/二次验证；Agent 随即完成新 claim、Owner 激活与跨机登录。
2. 配置 Windows Authenticode 与两条 Mac 签名/notarization lane；生成三个 operator-owned handoff。
3. Linux 发行机导入、seal、staging/full-download 校验并发布官网固定版本文件。
4. Windows/macOS 从官网完成真实下载安装、连接同一中心 OC、Workbench、重启和卸载验收。

