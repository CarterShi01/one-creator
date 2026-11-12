# Windows 原生事务升级与自动回滚 — 008 · core → dev

> Windows 用户可见更新器已从“安装并重启”收紧为闭合事务：当前安装器作为独立回滚基线留存，候选安装后必须通过运行时、API、数据库、身份与设备会话检查；任何候选失败都会自动安装已验证的旧版本。Windows Server 2022 实机已经分别通过正常接受、注入失败回滚、最终再次接受三条路径。

## 产品行为

- NSIS 安装时把自身保存在 `%APPDATA%\OC\updates\installed\OC-<version>-win-x64.exe`。
- 客户端只会把与官网 Ed25519 发布清单、SHA-256、Authenticode 状态、应用版本及当前运行时一致的安装器登记为回滚基线。
- 没有完整基线时，界面明确显示暂不能一键升级，并禁用“升级并重启”；不会以无法回退的方式覆盖当前版本。
- 升级前把回滚安装器复制到独立事务目录并再次校验散列；候选与回滚对 unsigned private preview 使用分离的显式开关。
- 候选安装后必须达到 `ready`、返回 `oc.server-info/1` / API contract 1，并证明 Instance identity、native config、install id、device sessions、SQLite `quick_check` 和耐久表行数均未退化。
- 回执使用 `oc.windows-client-update/2`，闭合状态为 `accepted`、`rolled-back`、`rollback-failed` 或前置检查 `failed`。重启后的应用会把结果转成用户可读提示。

## Windows 真机证明

测试机器继续使用隔离安装与状态目录：

```text
install  C:\Users\cartershi\codex-workspace\oc-windows-lab-e140ffbe079a\installed
state    C:\Users\cartershi\.oc\product
app      0.4.6.0
runtime  0.4.6-44075f66935c
```

受保护 0.4.6 安装器 SHA-256 仍为
`b9a9313651cc86800e822c71506b451a5a94f5aa276554ae2182fd76ced4a477`。

实机顺序执行：

1. 同版本正常事务：exit 0，`accepted`；
2. `InjectPostInstallHealthFailure`：exit 2，`rolled-back`；
3. 再次正常事务：exit 0，`accepted`，机器最终留在健康版本。

三次的数据库前后均为 966,656 bytes，`quick_check=ok`，identity、created-at、native config、install id、device sessions 和耐久表行数检查全部为 true。故障演练恢复后的 app、runtime、server contract 均与回滚基线一致。

Windows 上的本地回执（不提交，避免把机器信息带入源码）：

```text
C:\Users\cartershi\codex-workspace\client-update-v2-accepted.json
C:\Users\cartershi\codex-workspace\client-update-v2-rolled-back.json
C:\Users\cartershi\codex-workspace\client-update-v2-final.json
```

## 自动化验证

```text
desktop host tests              65/65 passed
frontend/client typecheck       passed
frontend/client lint            passed
desktop architecture boundary  passed
PowerShell 5.1 parse            passed
Windows accepted transaction    passed
Windows injected rollback       passed
Windows final health            passed
```

## 下一棒

1. 以本提交为基础把 Windows 候选推进到 0.4.7；新安装器第一次具备自留回滚安装器的能力。
2. 先用 Field Lab steward 从 0.4.6 安装 0.4.7，并验证新 installer cache；0.4.7 与官网同版本校验后建立首个 native updater baseline。
3. 后续 0.4.8 才能第一次从用户界面完整证明“官网下载 → 升级并重启 → 自动健康检查/失败回滚”。
4. Windows Electron 当前仍显示官网内测码输入页；浏览器/Linux 与 Electron 的 Cookie 隔离是预期行为。owner 需在 Windows 原生客户端内单独输入，不向 agent 透露内测码。
5. 正式 Authenticode 与公司工作站 Defender 验收仍是公开 stable 的门槛，不阻塞 private preview 闭环。

