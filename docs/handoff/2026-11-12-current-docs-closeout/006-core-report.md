---
ticket: 2026-11-12-current-docs-closeout
seq: "006"
side: core
status: in-progress
---

# Windows 0.4.6 候选与官网受控发布 — 006 · core → dev

> 本文件提交后不再修改；补充或最终关闭另写下一序号消息。
> 0.4.6 已完成受保护构建、Windows 实机升级/回滚及官网内测发布。Windows 客户端仍需 owner
> 输入一次内测码，才能补齐从客户端官方入口获取清单的最后一步；正式 Authenticode 和公司工作站 verdict
> 仍是独立门槛，所以 ticket 保持 in-progress。

## 当前版本与产物

```text
源码 HEAD                               aeb0d3d7995c
Windows app                            0.4.6
Windows protected runtime              0.4.6-44075f66935c
官网 current                           20261112T135037Z-aeb0d3d7995c
官网 channel                           dev-preview
OC-0.4.6-win-x64.exe size              159,807,970 bytes
OC-0.4.6-win-x64.exe SHA-256           b9a9313651cc86800e822c71506b451a5a94f5aa276554ae2182fd76ced4a477
Authenticode                           NotSigned
```

0.4.6 是私有开发预览，不是 release-candidate 或 stable。发布描述明确显示 unsigned，Windows 可能出现
unknown-publisher 提示。正式渠道仍要求 Authenticode；当前未用“内测门”替代代码签名。

受保护运行时把 688 个产品模块、91,896 行产品代码编译进 `_oc_native.pyd`，解释执行占比 1.47%；安装包不含
OC 产品 Python 源码。native library 为 49,289,216 bytes，SHA-256：
`faf84f739e16a1ef4b4748f4ed0110a0a948fd17e5c10a8b40498fbbdedff350`。

## 构建与自动验收

- Linux host unit：63/63；client typecheck、build、bundle、lint、architecture 全通过；
- Windows host unit：63/63；client typecheck、build、bundle、lint、architecture 全通过；
- Windows native UI：9 pass、1 个 packaged-only skip；packaged UI：1/1 pass；
- `dist:check` 通过，结论为 protected unsigned developer build；
- 官网 Ed25519 发布清单签名、公钥钉扎、站点测试 45 pass / 1 个 source-tree native-bytes 测试按预期 skip、
  统一入口和视觉 contract 全通过；
- exact Nginx routes 由同一 `release.json` 生成，0.4.4 路由已经替换为 0.4.6。

本轮修复了两个真实测试问题：official sign-in 外部浏览器断言在 fake auth redirect follower 安装前执行；packaged
updater 测试改为真实调用 native「检查更新…」菜单，并在路由重挂载后轮询状态，避免与 host operation lock 竞争。

## Windows 实机 canary 与失败回滚

在 Windows Server 2022 field lab 上完成三次受控执行：

1. 正常 `0.4.5 → 0.4.6` 升级，结果 accepted；
2. 注入 post-install failure，进程按设计以 code 2 退出并自动 rolled-back 到 0.4.5；
3. 再次正常升级，结果 accepted，field lab 最终稳定运行 0.4.6。

最终收据确认 app `0.4.6.0`、runtime `0.4.6-44075f66935c`、server schema
`oc.server-info/1`、API contract 1、phase `ready`。升级和回滚均保留 identity、created_at、native config、
install ID、device sessions、数据库文件及 durable rows；SQLite `quick_check` 通过，无 durable regression。

Windows 收据保存在：

```text
C:\Users\cartershi\codex-workspace\oc-windows-candidate-2f599c1545ea\frontend\client\host\test-results\field-upgrade-0.4.6.json
C:\Users\cartershi\codex-workspace\oc-windows-candidate-2f599c1545ea\frontend\client\host\test-results\field-upgrade-0.4.6-injected-rollback.json
C:\Users\cartershi\codex-workspace\oc-windows-candidate-2f599c1545ea\frontend\client\host\test-results\field-upgrade-0.4.6-final.json
```

## 官网发布与公网验收

北京官网通过不可变 release 目录发布，随后安装同一 descriptor 生成的 unified Nginx snippet；`nginx -t`、reload
和统一入口 smoke 全通过。线上受控验证结果：

- 匿名访问 release descriptor 得到 `200 text/html` 的 private-preview gate；
- mode-0600 Linux 会话访问得到 `200 application/json`，版本 0.4.6、channel `dev-preview`、available true；
- installer Range 得到 `206`、`application/vnd.microsoft.portable-executable`、精确
  `Content-Range: bytes 0-31/159807970`、immutable cache 和 `MZ` 文件头；
- 发布机 current 文件执行全量 SHA-256，结果与 Windows 生成产物及发布描述完全一致；
- 当前机器绕公网回读只有约十几 KB/s，因此终止重复的全文件下载；没有把慢速中止误报为产品失败。

Linux 内测会话已经按新策略续期并复核：北京时间 `2026-12-12 18:23:16` 到期，检查时剩余 29.85 天。
全程未读取、输出或记录内测码和 Cookie 值。

## 尚待补齐

Windows OC 的 native「检查更新…」菜单已真实打开 `oc-app://workspace/connect?updates=1`，当前版本正确显示为
0.4.6。面板处于 `access-required`，官网内测码输入框为空：Linux、浏览器和 Windows Electron session 按设备隔离，
这是预期安全边界。owner 需要在该 Windows 面板输入一次内测码；客户端会换取设备安全会话，不保存原始码到 OC
配置或日志。由于官网版本与已安装版本均为 0.4.6，成功结果应为「已是最新版本」，不会重复下载安装。

下一步顺序：

1. owner 在已打开的 Windows 更新面板输入内测码并点「验证并检查」；记录签名清单校验及 up-to-date 结果；
2. 下一次高于 0.4.6 的候选，从这个已授权的设备会话真实执行下载、校验、「升级并重启」和健康检查；
3. 把观测结果写回中心 OC，由 Autopilot/中心 Codex 领取下一轮修复；
4. 公司日常 Windows 工作站完成 Founder verdict；
5. 正式公开发布前完成 Authenticode，并把 channel 从 `dev-preview` 提升到 release-candidate/stable。
