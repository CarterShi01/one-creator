---
doc: design
title: "接入与初始化 — oc join/sync 与项目锚"
status: current
adrs: ["0113", "0112", "0110", "0061", "0040", "0039", "0038", "0007", "0094"]
last_reconciled: "2026-08-15"
---

# 接入与初始化

## 0. 用户模型

用户只需要安装 `oc`，然后在项目目录接入：

```bash
curl -fsSL http://<brain>/oc | sh
oc join [project-slug]
```

`join` 惰性确保本机目标 Hand 的 Distribution package 已安装，再创建/确认项目锚、Brain registry 和
工作空间视图。声明更新后运行 `oc sync`；异常运行 `oc doctor`。

## 1. 项目锚

`.oc/project` 是当前目录 opt-in OC 的唯一真相：

- 有锚：lifecycle policy、squad 与 Domain entrypoint 可读取对应 project context；
- 无锚：项目级行为静默，不按 basename 或 git remote 猜测接入；
- `OC_PROJECT` 可作为显式自动化覆盖；
- 旧 `.oc-project` 不再读取。

命令/Skill 可以在 Hand 的全局 plugin 列表中可见，但不主动执行；项目副作用仍必须由锚与 Brain policy
共同放行。

## 2. `join` 的原子职责

1. 探测已登录的 CC/Codex，或使用显式 `OC_HAND`；
2. 从 Brain 获取版本化 manifest/package，校验 digest；
3. 通过 Distribution applier 安装 target-native plugin/profile；
4. 创建 `.oc/project` 锚并确保本地 Git/records 基础；
5. 幂等确保 Brain project registry 与 workspace view；
6. 输出 `doctor` 可复核的 release、Brain 和项目状态。

`join` 不编译 Team、不部署 Brain/Storage、不复制账号凭证，也不安装 Runner。

## 3. `sync` 与 `doctor`

`sync` 只把本机 OC-owned 内容事务化收敛到已发布 release：prepare、native validate/register、commit，
失败精确 rollback。`doctor` 同时检查：

- Brain health 与 McpClientManifest；
- 目标原生 plugin/marketplace/profile 注册；
- owned-file ledger 与 release digest；
- `.oc/project` 锚和必要的 project context。

## 4. Runner

Runner 是独立二级能力，必须显式安装：

```bash
oc runner install
oc run status
```

它不随 `join` 或 `sync` 偷装，且继续复用本机自己的 Agent 登录态；凭证不上传 Brain。

## 5. 隔离不变式

- 没锚不产生项目级副作用；
- 用户配置和未知文件默认不覆盖；
- package 不含 repo source 或 secret；
- Brain endpoint 由 manifest/安装 stamp 管理，不靠 Team Role 推断；
- 多次 join/sync 幂等；
- 失败时 ledger 与原生注册共同回滚到上一个已提交状态。

详细安装事务见 [`install-architecture.md`](install-architecture.md)，目标投影见
[`platform-projection.md`](platform-projection.md)。
