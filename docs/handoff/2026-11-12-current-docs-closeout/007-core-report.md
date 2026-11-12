---
ticket: 2026-11-12-current-docs-closeout
seq: "007"
side: core
status: in-progress
---

# 0.4.6 观察回流与升级收据自动化 — 007 · core → dev

> 本文件提交后不再修改；补充或最终关闭另写下一序号消息。
> Windows VPS 已把 0.4.6 日常健康与 accepted 升级收据回写中心 OC；Windows native updater
> 仍等待 owner 输入设备内测码，公司工作站 founder verdict 仍未演练，所以 ticket 保持 in-progress。

## 0.4.6 实机观察已进入中心 OC

Windows Server 2022 field lab 用受保护 0.4.6 运行时执行
`windows-field-observe.ps1`，实测结果：

```text
app                              0.4.6
runtime                          0.4.6-44075f66935c
app process                      running
loopback health                  true
direct OAuth MCP                true
SQLite quick_check              ok
retained Tasks / comments       3 / 1
Defender                         disabled
founder verdict                 未演练
```

Defender disabled 是这台 disposable Windows Server 的真实 posture；它不阻塞私有技术 canary，但不能替代
“Defender 保持开启”的公司工作站 acceptance。

安装在 Linux 中心机上的受保护 Autopilot 0.1.6 验证报告后，把它作为 comment 写入
`work://task/7`：

```text
daily health fingerprint
0b9c80ed7fb4ccb4b7020974e47be81e889628146bfdfbc2c68f6e49565a6167

upgrade accepted fingerprint
34368fa7a7971b348dbbb3619a6f2a0e41aca46e3b475e3612199962422f0f4d
```

两份报告首次提交均为 `deduplicated=false`，立即重放均为 `deduplicated=true`。Autopilot doctor 随后确认中心、
本机凭据、Project、MCP、Omnigent、Codex 和 systemd service 七项全绿。两份报告 severity 均为 `none`，因此
不能被 `field-report route` 放大成自动修复 Task。

## 升级收据现在能直接生成观察

`windows-field-observe.ps1` 新增可选 `-UpgradeReceipt`，只接受闭合的
`oc.windows-field-upgrade/1`：

- exact top-level / candidate / rollback fields；
- status 只能是 `accepted`、`rolled-back` 或 `rollback-failed`；
- completed receipt 必须证明 health 与 preservation；
- candidate/rollback 必须有合法 app version、runtime source revision 和 SHA-256；
- 输入必须是 absolute local-drive、regular、unlinked file；
- report 只记录候选身份、最终结果、receipt 安全文件名和 SHA-256，不复制本地路径、failure text 或日志；
- `accepted` 映射到健康、不可路由的 severity none；`rolled-back` 映射 high；`rollback-failed` 映射 critical/data-risk；
- completed receipt 声称的最终 runtime/app 必须与当前安装一致，否则在写报告前 fail closed。

真实 Windows PowerShell 验证：

1. `field-upgrade-0.4.6-final.json` 生成 source `upgrade`、candidate result `accepted`、
   receipt SHA-256 `2481892bbf52cce9a7a29970d5b535f80ed90606acd5e12cf4f7926c299fefd1`；
2. 历史 injected rollback 收据声称最终应为 0.4.5，而当前机器已再次升级到 0.4.6；collector 正确拒绝
   `Installed OC does not match...`，且没有创建输出文件；
3. 合成的结构合法 rolled-back fixture 以当前 0.4.6 同时作为 rollback target，只用于控制流测试；collector
   写出 severity high / rollback-impact rolled-back / result rolled-back 报告，并以 code 2 退出，随后删除 fixture；
4. 生成的 accepted observation 通过受保护 Autopilot schema/secret validator，并幂等写入中心 Task 7。

Host 测试 63/63 全通过。测试同时移除了 updater 对官网版本 `0.4.4` 的陈旧硬编码：现在从已签名的真实
release descriptor 推导 expected version，后续发布不会因测试夹具忘记改号而产生假失败。

## 下一步

1. owner 在 Windows OC 已打开的「应用更新」面板输入一次内测码，验证官网签名 feed 返回
   `up-to-date 0.4.6`；
2. 下一版候选使用同一 Windows 设备会话执行 native updater 下载与升级；升级 steward/客户端产生收据后，
   collector 直接生成 upgrade observation；
3. 若结果 rolled-back/rollback-failed，负责人核对 Task 和 fingerprint 后才显式 route 给 Linux Fixer；
4. 修复后构建更高版本私有候选，再做 canary/rollback/re-observation；
5. 公司工作站完成真实日常使用和 founder verdict，正式签名继续作为公开 release 的独立门槛。
