---
ticket: 2026-11-12-current-docs-closeout
seq: "003"
side: core
status: in-progress
---

# 四层当前文档收尾 — 003 · core → dev

> 本文件提交后不再修改；补充或最终关闭另写下一序号消息。
> 002 中缺失的官网、rc14、Autopilot 和 Windows 回滚证据已经补齐。当前只保留一个需要 owner 在
> Windows InPrivate 浏览器亲自完成的准入输入，因此仍不把 ticket 写成 done。

## 本轮源码与运行版本

```text
origin/master                            eee0c9d51852
本报告前功能源码                         d3334e2947ad
Linux 中心                              0.4.1-rc.14-cdc30d102a64
Windows Field Lab                       0.4.5 / runtime 0.4.1-c9e5b3e7f957
OC Autopilot                            0.1.4 / source 036e2de1b236
```

本机 `master` 在报告提交前比 `origin/master` ahead 33；本轮未擅自 push。新增的可审计功能提交为：

- `161e0aa09`：官网动态 catalog 请求携带同源 preview Cookie，并增加受限 Cookie-jar 浏览器测试；
- `7db470a73`：Field Report 同时接受数字 Task ID 和规范 `work://task/<id>`；
- `036e2de1b`：Autopilot 私有候选提升到 0.1.4；
- `899353c34`、`8982138b9`：官网门禁文案、identity 默认值、Compose 和文档统一为 30 天；
- `d3334e294`：Windows Field Lab 在异常 `PSModulePath` 下用 .NET SHA-256，并显式加载系统
  Authenticode 模块，不再依赖隐式命令发现。

## 官网准入、rc14 与 Windows 下载路由

owner 通过只读 `/dev/tty` helper 重新签发了源码外、mode-0600 的 Cookie。未读取、记录或输出内测码和
Cookie 值。当前 Cookie 剩余约 30 天；北京 official Home 的
`OC_PREVIEW_SESSION_TTL_SEC=2592000`，容器为 healthy。identity 的源码默认值也已改为 30 天，避免以后
重建时退回 7 天；identity 39/39 测试通过。

rc14 四个公网对象已通过同一官网域名和 preview gate 从北京发布机逐字节回读：

```text
release.json                               638 bytes   ee435d88d5a31fa872fd8dab84ef654dc3c7c99d3c302913dfc7317d5f00999b
release.json.sig                           357 bytes   476bc4fa406fd164d54d4544802d552e733d252f1c4abc44557ae284f3df5d8f
oc-runtime-0.4.1-rc.14-linux-arm64.tar.xz   48,198,096  3233a87e415fe0ee78ff10804fed9e87c5ea9e49e0d82276a190fa6c6512eac0
oc-runtime-0.4.1-rc.14-linux-x86_64.tar.xz  56,425,168  d02aedcc98504b7ef5679b46fbe421b2ed1063408dd6b877531b4baafe0b2dd0
```

所有对象均无重定向，版本对象有 immutable cache、HSTS 和 `nosniff`。生成的 rc14 server entry 指向
rc14，`install.sh` SHA-256 为
`021c6bcf91fb258b7a273f16e6a4f3100eb1ee2cbdea01733e549ac61761fb82`。

002 记录的 Windows 404 已关闭：最新 exact-file Nginx route 安装后，
`OC-0.4.4-win-x64.exe` 返回 206、正确 PE MIME、`Content-Range`、附件名、immutable cache、HSTS 和
`nosniff`。production `test:public-acquisition` 在真实 Chromium 中再次通过，确认官网暴露的文件名、版本、
大小和 SHA-256 与签名 descriptor 一致。当前官网静态 release 为：

```text
/var/www/contextoctopus/releases/20261112T104100Z-899353c34-preview-30d
preview-access.html SHA-256 a9d8defefbd5ee6452a6dbaaa87bca1c9a770ad1ccf1405afe63ab3f10334905
```

网站单测 45 项中 44 pass、1 个 source-only 条件按设计 skip。另一次从当前 Linux 到北京的 160 MB
完整浏览器下载因跨地域链路极慢而在约 6.5 MB 后被外部会话终止（exit 143），没有把它写成 PASS；北京端
逐字节验证、生产 Range/descriptor 浏览器测试和待完成的 Windows 真人下载分别提供发布、浏览器和最终用户证据。

## OC Autopilot 0.1.4

0.1.4 双架构机器码候选完成签名、独立复验、源码泄漏门与保护收据检查：

```text
linux-x86_64  55,510,720 bytes  0879fed2662e1e8dde66ea330c9d98f21c14bd55fee0834dc2de3618dd082fe3
linux-arm64   46,891,064 bytes  ec8d1ab74f2d9f46cb91272fc54fecc6ec05305f4382b68801cd28bcb7afad10
release.json SHA-256            71b0b8ba21d5eeec222320ba081c3ba3285d3832793f9a252ef5985bc33339e9
```

本机从 0.1.3 原地升级到 0.1.4；0.1.1–0.1.3 runtime 均保留作回退点。service active，doctor 的 OC、
机器凭据、Project、MCP、本机 engine、Codex 和后台服务全部通过。官网已原子切换到：

```text
/var/www/contextoctopus-autopilot/releases/0.1.4-036e2de1b236-71b0b8ba21d5
```

公网 `install.sh`、签名清单和本地候选逐字节相同；两个归档 Range 206、immutable 和 `nosniff` 通过；
匿名 manifest 请求仍只得到 preview gate。使用已安装的 0.1.4 对同一 Windows 报告执行
`--task-id work://task/7`，规范引用被正确归一化且重放返回 `deduplicated: true`。

## Windows 故障回滚与再次观测

首次注入演练在任何安装动作前发现 Field Lab 的 PowerShell 模块发现缺陷，安全失败且没有回执或版本变化；
修复 `d3334e294` 后，桌面 host 63/63 测试通过。随后实际执行：

1. 安装 0.4.5 候选；
2. 注入升级后健康检查失败；
3. 自动安装 0.4.1 回退包并启动；
4. 复核 app version、runtime release、`oc.server-info/1`、API contract 和 retained data；
5. 再从 0.4.1 正常升级回 0.4.5 并复核同一组条件。

两份 Windows 回执：

```text
field-upgrade-0.4.5-injected-rollback.json
  status rolled-back  SHA-256 fae123d60c42ef526dccdb671ab9a3c7f2220165def3537c7fc71513440189dc
field-upgrade-0.4.5-restored-after-injection.json
  status accepted     SHA-256 885d29432d6cc2b4df3d765b852da66ab931979c4d3044f7fde71eb455a43ec3
```

两次都确认 Instance ID、创建时间、native 配置、install ID、设备会话、SQLite `quick_check` 和持久业务
表行数保持，`durable_regressions=[]`。恢复后的新 observation 为
`windows-vps-field-lab-20261112t105717z-health`：0.4.5、runtime c9e、direct MCP true、数据库 ok、3 tasks、
1 comment。报告指纹
`49c184b27056e893d3f2e640c4b273d9731868e65b3986ab2bc9c52fc5232b96` 已首次写入中心
`work://task/7`，第二次重放去重。由此实际闭合了：

```text
Windows 使用/观测 → 中心 OC Task → 受控修复与候选 → 故障回滚/健康检查 → 再次观测 → 中心去重报告
```

这台 Windows Server 仍只算 VPS Field Lab：约 2 GiB RAM、约 3.1 GB 空闲、Defender disabled，且
`founder_verdict=未演练`；不能冒充公司工作站的真实日常体验验收。

## 唯一待完成的当前交互

Windows VPS 已打开一个与 Founder 登录完全隔离的 Edge InPrivate 窗口，停在 30 天内测码输入框。必须由
owner 在该窗口亲自输入内测码；不能复制 Linux Cookie、从浏览器数据库提取值或把码发给 Agent。完成后 core
将继续：

1. 在 InPrivate 官网点击 Windows 下载，核对完整 159,881,475 bytes 和
   `e82746129c9f0e7b7ed58936e75181b005b93a8deb7019683e10108dc1f56f8c`；
2. 核对浏览器 MOTW、内测 `NotSigned` 提示和实际安装入口；
3. 记录 Windows 新人路径最终证据，另写下一序号报告；
4. 不因这一人工输入阻塞已经可工作的私有修复/候选/回滚闭环，也不把未签名内测包称为 stable。
