# Windows 客户端更新器 0.4.4 验收

- 候选：`OC-0.4.4-win-x64.exe`
- 大小：`159881475` bytes
- SHA-256：`e82746129c9f0e7b7ed58936e75181b005b93a8deb7019683e10108dc1f56f8c`
- 通道：`dev-preview`
- Authenticode：`NotSigned`（仅允许在官网内测码之后；不属于匿名稳定发行）
- 内核 release：`0.4.1-d3747ad46604`

## 已通过

- Windows 原生构建、包内 runtime 与产品保护检查。
- Packaged Electron 首屏与真实“应用更新”面板检查。
- 官网 Ed25519 清单签名、精确版本/文件/大小/SHA-256 合同，以及篡改拒绝测试。
- 更新 helper 在继承异常 PowerShell 模块路径时仍能显式加载系统 Authenticode 模块；错误 SHA-256 在创建安装目录之前失败关闭。
- Field Lab 从已安装候选替换为最终 0.4.4 字节后：Instance ID、创建时间、native 配置、安装 ID、设备会话、数据库完整性及持久业务表行数全部保持。
- 更新后 app version `0.4.4.0`、server schema `oc.server-info/1`、API contract `1`、phase `ready`。
- 官网真实浏览器呈现版本 `0.4.4`、160 MB、未签名警告、精确文件名与 SHA-256；页面不再宣传已退役的 Hermes。

## 尚未宣称

- Windows Authenticode 与匿名 stable 下载仍未完成。
- 用户客户端自动回滚仍未开启；自动回滚目前属于发布前 Field Lab canary。
- `0.4.3` 不含更新器，因此首次进入 `0.4.4` 需要官网手动安装一次。
