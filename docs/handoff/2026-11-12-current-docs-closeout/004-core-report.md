---
ticket: 2026-11-12-current-docs-closeout
seq: "004"
side: core
status: in-progress
---

# 四层当前文档收尾 — 004 · core → dev

> 本文件提交后不再修改；补充或最终关闭另写下一序号消息。
> 本轮关闭了 Autopilot 与当前 Omnigent bundle-session API 的真实兼容缺陷，并完成一次运行中升级；Windows
> 官网原生下载仍未完成全文件 SHA/MOTW 验收，所以 ticket 继续保持 in-progress。

## 源码与版本

```text
origin/master                            eee0c9d51852
本报告前主仓库                           80307f5dff5d
Linux 中心                              0.4.1-rc.14-cdc30d102a64
Windows Field Lab                       0.4.5 / runtime 0.4.1-c9e5b3e7f957
OC Autopilot                            0.1.6 / source 80307f5dff5d
```

主仓库在本报告前比 `origin/master` ahead 36；本轮未擅自 push。新增提交：

- `8ba47d277`：Autopilot 本机驱动器创建并核验托管 Git worktree，bundle session 只接收准确 workspace，
  不再向新版 Omnigent 的 multipart metadata 发送已被拒绝的 `git` 字段；
- `80307f5df`：systemd 安装显式 `daemon-reload → enable → restart`；正式安装器识别已有运行服务并在
  原子替换 `current` 后自动切换后台进程。

Autopilot 43 项单元测试、真实 OC lease 端到端和 8 项发布测试通过。驱动器回归覆盖托管 worktree 创建、
重开复用、外部已签出分支拒绝接管，以及 bundle metadata 不含 `git`。

## 30 天官网准入

owner 重新输入内测码后，Linux 的 mode-0600 Cookie 精确到期时间为：

```text
2026-12-12T10:23:16Z（北京时间 2026-12-12 18:23:16）
```

携带该 Cookie 的官网请求返回真实内容；匿名下载对象请求得到 `text/html` 的 preview gate 字节，只有授权请求
得到对应机器码 MIME。没有读取、记录或输出内测码和 Cookie 值。

## Autopilot 0.1.6 受保护发布与真实升级

双平台机器码、签名清单和安装脚本通过独立 verify：

```text
linux-x86_64  55,535,180 bytes  feeca162a722ebff4021063577f5d12543c146adaa964fa95d4d6f948bce1259
linux-arm64   46,895,656 bytes  2698b5b8981d8be0b0969528430b36e717605ce00b68ab0d59b0fac472c6bc6c
release.json SHA-256           5d82015615f9b169b6862ead02d9cffcd8f5fb9d475a7214bbf0523558226bc7
install.sh SHA-256             377f7964a8043ebb174987812cc3039639da4b01660081193145d9e4a8324bdd
```

0.1.5 首次安装测试暴露 `enable --now` 不会重启已运行旧进程；修复后，用 0.1.6 正式离线安装器在 Task 9
运行期间做了真实升级。安装器把 systemd 主进程从 PID 3693564 切到 3699962，原租约被优雅交回；新服务
随后从最新 `80307f5df` 创建 `oc-windows-field-lab-9-a6` worktree 并重新领取同一 Task。`doctor` 的中心、凭据、
Project、MCP、Omnigent、Codex 和后台服务七项全部通过。

北京官网已原子切换到：

```text
/var/www/contextoctopus-autopilot/releases/0.1.6-80307f5dff5d-5d82015615f9
```

公网授权回读的 `release.json` 身份正确，`install.sh` 与本机构建逐字节相同；授权 archive Range 返回
`application/x-xz` 与 XZ 首字节，匿名请求仍只得到 preview HTML。

## Windows 官网下载与自动修复 Task

Linux 端独立 Range 探针和 Windows Edge 都观察到北京到测试机链路严重波动。严格脱敏报告
`observation-20261112T111600Z-official-download.json` 的指纹为
`4eff02411d569383dfa4f32e217885da059f824200d62316a46a5785a302d50c`，已写入来源
`work://task/8`，并显式路由为 Fixer `work://task/9`。

0.1.4 曾因新版 Omnigent multipart `SessionCreateMetadata` 拒绝额外 `git` 字段而连续 HTTP 400；0.1.5/0.1.6
切换为驱动器托管 worktree 后，Task 9 会话成功启动、持续运行、没有权限等待或重开。会话曾尝试一个
File System Access API 并行 Range 原型；core 复审发现官网已经协商 HTTP/2、构建期 descriptor 的 URL 为 null，
并且未证明保存后的 `.exe` 仍有 `Zone.Identifier=3`，因此要求不得作为默认路径。Windows 真机又观察到 Edge
未签名文件安全提示；选择「保存」后下载项仍为 paused，点击浏览器原生「恢复」曾短时升到约 836 KB/s，随后
又跌回个位 KB/s。Fixer 已撤回未验证原型，worktree 恢复干净，并把进度写回中心 Task。

当前第二次 Edge 原生下载仍在进行，尚不能声称 159,881,475 bytes、
`e82746129c9f0e7b7ed58936e75181b005b93a8deb7019683e10108dc1f56f8c`、Authenticode `NotSigned` 和
MOTW 已完成整链验收。Windows 客户端 0.4.5 的「应用更新」仍停在官网内测码输入状态；Linux Cookie 不会
被复制到 Windows，owner 需要在 Windows 客户端单独输入内测码后才能完成 updater 真实下载/校验流程。

## 后续顺序

1. 保留浏览器原生下载和安全提示，等完整文件完成后核对 size、SHA-256、Authenticode 与 ZoneId=3；
2. 只接受有 Windows/Edge 实测加速且不削弱 MOTW、签名清单和 Cookie 边界的下载优化；跨地域稳定性最终应由
   正式 CDN/对象分发解决，不能用未经验证的浏览器写文件捷径冒充；
3. owner 在 Windows 客户端更新区输入内测码，完成 0.4.5 → 当前官网候选检查、下载、健康检查与失败回滚；
4. 公司工作站的真实日常体验、Founder verdict 和正式 Authenticode 仍是独立最终门槛。
