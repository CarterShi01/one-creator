---
doc: evidence
title: "O1 显式 pinned SSH Git 网络传输"
status: local-implemented-production-blocked
last_reconciled: "2026-09-11"
---

# O1 真实 SSH Git 网络层

## 范围与安全边界

本次不是把 local bare 包装成网络支持：真实 OpenSSH 客户端与 AsyncSSH 服务端在 TCP loopback 上完成
hostkey 校验、公钥认证、Git upload-pack/receive-pack、GPG 密文发布与 clone、解密、owner restore。
保留原 file adapter，默认不启用网络；生产支持显式 SSH，HTTPS/LFS/scp shorthand/IPv6 暂不支持。
生产 remote/key/维护窗口、ACL/配额/RPO/RTO 未获准/未验证，不能据此宣称已完成生产离机恢复。

- [transport.py](../../ops/recovery/transport.py)：严格 ASCII `ssh://user@host[:port]/absolute-repo`，
  禁 URL password/token/query/fragment/escape/options/helper；只准精确 pinned known_hosts 一条 host/key。
- [orchestrator.py](../../ops/recovery/orchestrator.py)：独立可信配置的 identity/pin 引用，经现有 DirectoryBoundary、
  nofollow、当前 UID、0600单链接普通文件、私密父目录检查，重验 fd 后安全冻结到 job staging。
  不读真实个人 SSH home。receipt 只存 config/transport/repo/identity定位/pin定位与hostkey摘要，不存私钥内容或URL。
  不 hash 私钥内容；替换同定位私钥视为该受信身份文件的管理员轮换。pin 内容变化即使路径不变也触发身份变更。
  配置变化默认拒绝，只有 exact challenge 的 approved restore 可以兼容；旧 file receipt 合同保留。
- [ssh_client.py](../../ops/recovery/ssh_client.py)：LF冻结的独立 `python3 -I` trampoline，固定 `/usr/bin/ssh`，
  不经本地 shell，严格校验 Git argv，仅准确定地址的 upload-pack/receive-pack。
  `-F /dev/null` + strict host checking/batch/identities-only、无 agent/config/proxy/forwarding/cert 自动加载。
  SSH 协议的远端 exec 命令只由固定 Git service 与严格字符集路径组成，不是任意 shell 入口。
- [process.py](../../ops/recovery/process.py)：每次唯一 file **或** ssh whitelist，环境净化不继承凭证/命令变量；
  clone 走相同策略；SSH exec 保持在调用者 deadline/进程组/subreaper 下，错误只静态 reason，不输出 stderr。
- [payload.py](../../ops/recovery/payload.py)：只提交 `payload.gpg`，固定作者和提交者
  `cartarshi <cartarshi@users.noreply.github.com>`，不加 AI 签名。empty-expected lease 原子创建 ref，
  不是允许覆盖的 force；确认 porcelain 为 new ref，既有/竞态 same-OID `up-to-date` 也拒绝。
  remote HEAD 后仍真实 clone，验证对象字节数/hash，解密/plain hash/owner manifest/restore 分层记证据。

源码原先三处错误的公司身份（发布代码、篡改 fixture、作者断言）已修正；不改全仓历史、用户 Git config，
不提交/推送源码、不部署/停服务、不读取真实 .env/DB/private key/token/provider 私有状态。
所有本次 Git commit/push 都限定临时 fixture。工作区原有改动保留。

## 测试隔离与复现

[ssh_fixture.py](../../ops/tests/ssh_fixture.py) 使用成熟 AsyncSSH 2.22.0，仅测试依赖，未引入生产依赖。
本机未安装 sshd，未改系统服务；依赖通过安装器隔离放到 `/tmp/oc-o1-ssh-test-deps`，没有修改仓库 venv。
准备安装访问过包镜像；后续测试不下载、不访问公网。Python3.14依赖不混入3.12/3.11兼容探针。

[ssh_loopback.py](../../ops/tests/ssh_loopback.py) 必须经 `unshare --user --map-root-user --net`，
内核接口枚举确认只有 lo 后启用；server 仅监听127.0.0.1临时端口，无公网接口、路由、listener。
此隔离也约束 native Git/OpenSSH。普通测试继续默认 file Git；Python audit guard 限制 connect/bind/DNS。
测试生成临时 SSH host/client key、GPG口令、bare仓及数据，关闭连接/回收Git children/销毁临时目录。
不根据 ambient environment 自动开启 SSH。缺依赖或 namespace 能力必须失败，不 skip 或 fallback mock。

统一 [full harness](../../storage/storage-ops/verify_owned_storage.py) 注册一个 SSH入口；source digest 覆盖新
transport/trampoline/server/test/入口全部文件和原source集合。旧97完整验收保留在
[历史最终状态](oc-owned-storage-final-status-2026-09-10.md)，不能与新测试相加冒充本次full。

```text
.venv/bin/python -B storage/storage-ops/verify_owned_storage.py --tier full --python312 /tmp/oc-p5-python-compat/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12 --python311 /tmp/oc-p5-python-compat/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 --compat-deps /tmp/oc-p5-python-deps --ssh-test-deps /tmp/oc-o1-ssh-test-deps
```

## 定向合同与调试记录

[selftest_remote_git.py](../../ops/tests/selftest_remote_git.py) 的13组合同：

1. CLI真实 backup→GPG→SSH push→SSH clone→decrypt→owner restore，核对SQLite字段/正文/ref、固定作者/提交者、receipt无secret。
2. URL credential/option/remote-helper/shell/percent/traversal与unsupported transport拒绝，不产生网络调用。
3. 无transport显式许可时禁止SSH（包括 Commands 默认 file 环境）。
4. 实际 hostkey mismatch，认证/服务未执行且静态脱敏错误。
5. 缺失/错误私钥真实拒绝，identity/pin权限/symlink/hardlink拒绝。
6. ambient SSH/Git/proxy/LD/Python config污染被净化，SSH调用不能转file/helper。
7. trampoline拒绝任意ProxyCommand/用户/路径/服务argv。
8. 真实SSH阻塞超时、调用进程组回收、隔离host未监听端口的connect失败。
9. transport/repo/identity locator/pin locator/同路径pin内容变更拒绝；exact approved restore实际成功。
10. 真实clone后payload SHA256不匹配失败，不仅查ref。
11. 空预期lease阻止快进覆盖；真实两并发create_ref只一个成功，包括same-OID竞争。
12. plan不读key、不执行进程；缺身份引用不是ready。
13. wildcard/CA/非精确pin与不安全staging路径拒绝。

调试如实记录：user namespace 无权读宿主PID1 namespace，改用内核接口枚举；Windows CRLF shebang
导致首次真实SSH无法执行，冻结时转LF后修复。首次双写者测试发现Git same-OID race返回up-to-date成功，
增加porcelain new-ref要求；不是降级/删除竞态断言。旧file37、P5恢复10、harness5及边界560/57先行通过。

## 最新完整验收

最终源码冻结后，从首项同步完整运行上述 full 命令，**98/98 个去重入口通过，0失败，1900.312秒**。
WSL临时日志目录 `/tmp/oc-owned-acceptance-nychmcea`，含001–098日志、完整argv/group/exit的summary.json及
source-start/end.json。不是沿用历史97通过数，也不是旧97+定向SSH的人工相加。

- summary：`status=passed, tier=full, planned=98, completed=98, passed=98, failure=null, changed=[]`。
- 起止源码摘要：`b9f4f289eb40fbd29f51244e075bc0e484ccdf5009cb068f92995f92a7d54d64`，共945文件。
  结束后的独立只读审计再次计算相同。此次收尾仅修改 docs 证据，不修改被测源码/owner README/配置。
- 分组（有交叉，不相加）：SQL/storage55、file-business10、TeamUsage17、Account/HTTP9、
  boundary2、harness1、layout1+layout-red1、Ops5、SSH1、兼容探针2；所有exit0。
- 第96入口为 `unshare --user --map-root-user --net ... ops/tests/ssh_loopback.py`，
  **13/13真实网络合同，39.064秒**。包含CLI GPG→push→clone→decrypt→SQLite/正文恢复、真实双写者竞争，
  hostkey/auth/timeout/注入/pin/identity/字节hash反例全执行，不跳过。
- 第97/98入口：实际 CPython3.12.14 / 3.11.16、SQLite3.53.1；3.12 lifecycle成功，3.11按合同fail-closed。
- 边界门560源码/57精确例外/0错误，未扩大例外表来放行SSH；新增安全文件冻结复用既有原语。
- 原O1 37/37及P5恢复10/10在本完整轮重新执行；旧灾备和source mutation门未删。

生产仍 `blocked-not-run`。没有主动联系生产远端、读取真实私钥/env/token、修改服务或源码commit/push。
剩余输入是专用生产远端/身份与独立可信pin、ACL/配额、owner全写者维护窗口及真实离机恢复验收，
而不是缺失的SSH网络实现。
