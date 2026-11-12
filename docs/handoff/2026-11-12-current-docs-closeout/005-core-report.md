---
ticket: 2026-11-12-current-docs-closeout
seq: "005"
side: core
status: in-progress
---

# 四层当前文档收尾 — 005 · core → dev

> 本文件提交后不再修改；补充或最终关闭另写下一序号消息。
> 本轮完成 30 天内测会话复核、官网新下载提示发布及线上双态验收；Windows 全文件下载和 updater
> 候选升级仍未完成，所以 ticket 保持 in-progress。

## 当前源码与部署

```text
origin/master                            eee0c9d51852
主仓库                                  0968c4b59613（ahead 39，未 push）
官网 current                            20261112T121218Z-0968c4b59613
Windows Field Lab                       OC 0.4.5
OC Autopilot                            0.1.6 / service active
```

本轮新增两项官网提交：

- `41ac28b12`：未签名 Windows 预览包明确提示用户保存后打开 `Ctrl+J`，如显示暂停只恢复一次，不要启动第二份下载；
- `0968c4b59`：运行时目录允许已批准 artifact 在缺少真实字节时安全降级为 `available: false`，同时继续严格核对
  version、channel、scope、文件名、大小、SHA-256、content type 和不可变同源 URL。

后一个缺陷只在 source-only 构建出现：批准描述中的 `available: true` 是发布意图，构建目录中的
`available: false` 是经文件核验得到的运行时状态；旧页面错误地要求二者相等，使合法的 fail-closed 目录也被拒绝。

## 构建与浏览器验收

source-only 路径通过 46 项 Node 测试（45 pass、1 项真实 native bytes 按预期 skip）、production build 和真实浏览器
宽屏、手机、中英文、暗色、无 JavaScript、账户、目录不可用、畸形目录与 relative-base 验收。

随后用本机受保护目录中的真实 Windows 包执行 `OC_DOWNLOADS_REQUIRED=1` 构建。浏览器完整读取并核对：

```text
OC-0.4.4-win-x64.exe
159,881,475 bytes
e82746129c9f0e7b7ed58936e75181b005b93a8deb7019683e10108dc1f56f8c
```

统一入口、视觉 contract 和 descriptor 生成的精确 Nginx download routes 均通过检查。北京官网原子发布后：

- 授权首页包含新的 Edge 保存/恢复提示；
- 授权 catalog 精确返回 0.4.4、size、SHA-256 和 `available: true`；
- 授权 Range 返回 `206`、64 bytes 和 `application/vnd.microsoft.portable-executable`；
- 匿名对同一 EXE URL 的请求仍只得到 `text/html` preview gate；
- 远端 current 文件 SHA-256 与发布描述一致。

独立 Playwright Firefox 匿名访问只看到内测门，页面明确显示访问保留 30 天。Linux 的 mode-0600 会话到期时间再次
核验为北京时间 `2026-12-12 18:23:16`；没有读取、输出或记录内测码/Cookie 值。

## Windows 实机仍在进行的门槛

Edge 原生下载仍在增长，最新界面证据约为 `45.2 MB / 152 MB`、`9.6 KB/s`、剩余约 3 小时。没有取消、重开或绕过
浏览器安全提示。完成后仍须核对最终 size、SHA-256、Authenticode `NotSigned` 和 `Zone.Identifier=3`。

Windows OC 0.4.5 的「应用更新」面板仍显示空的「官网内测码」输入框。浏览器、Linux 和 Windows 客户端会话隔离是
预期安全边界；等完整 acquisition 或高于 0.4.5 的候选发布后，owner 需在 Windows 客户端输入一次内测码，才能做
真实 updater 下载、校验、切换、健康检查和失败回滚。

Linux 中心 OC 回归正常：Autopilot 的中心、机器凭据、Project、MCP、Omnigent、Codex、systemd 服务七项 doctor
全部通过；根分区尚余约 12 GB，高于 5 GB 门槛。

## 下一步顺序

1. 保留当前 Edge 下载；完成后立即收集 size、SHA-256、Authenticode 与 MOTW 证据；
2. 发布一个版本号高于 Windows 已安装 0.4.5 的受保护候选，避免把 0.4.4 当作升级；
3. owner 在 Windows 客户端输入内测码，验证 updater 的下载、原子切换、启动健康检查与失败回滚；
4. 把结果写回中心 OC observation/task，再由 Autopilot 领取下一轮修复；
5. 公司日常工作站的 Founder verdict 与正式 Authenticode 继续作为独立最终门槛。
