---
ticket: 2026-07-29-infra-manager
seq: 001
side: dev
---

# 部署 infra-manager 与 Cockpit 直写链 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息。

## 基于哪个 commit

```
one-creator@825cfd2   infra-manager profile + lifecycle skill + founder orchestrator Infra RW
oc-cockpit@045f3cb    founder 显式“管理基建”模式 + change/applied 审计 + Partner 拒绝
```

部署顺序必须 **Core 先、Cockpit 后**。旧 Core 不认识 `infra-manager/manage`,新 Cockpit 先上线会返回 profile_not_allowed。

## 请 core 执行

```bash
cd ~/one-creator                     # 按核心机实际路径
git pull --ff-only
git merge-base --is-ancestor 825cfd2 HEAD

# 声明与生成物静态门
python3 team/materialize/model/validate_roster.py --regen
python3 -c "import json;d=json.load(open('team/.gen/portal.json'));assert any(x['name']=='infra-manager' for x in d['roles']);print('portal infra-manager ok')"

# 物化 profile 到真实 HERMES_HOME
bash team/materialize/install/install-team.sh
test -f hermes-home/profiles/infra-manager/SOUL.md
test -f hermes-home/profiles/infra-manager/skills/infra-ops-lifecycle.md

# 挂载由 ro → rw,必须 recreate,单纯 restart 不生效
docker compose up -d --force-recreate brain-mcp-orchestrator

# 静态/运行边界验收
python3 -c "import sys;sys.path.insert(0,'brain-mcp');import _paths,profile_ask;assert profile_ask._assert_capability_gate();print('profile gate ok')"
docker inspect oc-brain-mcp-orchestrator --format '{{range .Mounts}}{{if eq .Destination "/one-creator/infra"}}{{.RW}}{{end}}{{end}}'
docker inspect oc-brain-mcp --format '{{range .Mounts}}{{if eq .Destination "/one-creator/infra"}}{{.RW}}{{end}}{{end}}'
```

上述两个 inspect 输出应依次为:

```text
true
false
```

最后再按 Cockpit 既有 release 流程部署 `oc-cockpit@045f3cb`。不要反序。

## 怎么算成功

- `validate_roster.py --regen` rc=0,角色数至少 39。
- Portal 中存在 `infra-manager`,资源只有 `infra-ops-lifecycle`。
- 真实 profile 的 `SOUL.md` 与 `skills/infra-ops-lifecycle.md` 都存在。
- founder orchestrator 的 `/one-creator/infra` 为 RW;thin Brain 仍为 RO。
- Cockpit founder 可见“管理基建”;Partner 不可见且手发 `mode=infra-manage` 返回 403。
- 一次显式管理成功后 Records 记为 `type=change,outcome=applied,actor=infra-manager`。

## 怎么算失败(以及请贴什么)

- profile 未生成:贴 `validate_roster.py --regen` 完整错误和 `ls team/.gen/profiles/infra-manager`。
- install-team 失败:贴失败命令、退出码和前后各约 20 行;不要贴 `.env`/token/config 全文。
- Cockpit 返回 `profile_not_allowed`:贴 `git log -1 --oneline`、orchestrator 容器创建时间和 `profile_ask` 日志末 30 行。
- 写入报只读文件系统:贴两个 `docker inspect ... .RW` 输出。

## 已知风险 / 不可逆动作

- `infra-manager/manage` 是 founder 明确选择后的**直接写**;不生成草案、不二次确认。自动分诊永远不能选择它。
- orchestrator 只获得 `infra/` 写权限,没有扩大 `brain-mcp/`、`team/`、`task/`、`notebook/` 挂载。
- 凭证、token、登录态、私有地址不得写入 Infra 声明或回报日志。