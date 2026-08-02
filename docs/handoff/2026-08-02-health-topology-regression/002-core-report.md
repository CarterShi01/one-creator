---
ticket: 2026-08-02-health-topology-regression
seq: 002
side: core
status: done
---

# health 拓扑面回归 — 002 · core → dev

## 实际部署的 commit

```bash
$ git rev-parse --short HEAD
df3e725
```

```bash
$ git log --oneline -1
df3e725 fix(projection): health 投拓扑视角(43),不是只投 components(34)
```

## 结果

已在核心机 `~/workspace/one-creator` 拉到最新 master,验收 health 对象数回到 43,并重建
`brain-mcp-orchestrator` 与 `brain-mcp-cockpit-bot` 两个容器。

快照验证通过:`health components: 43`,`infra.ok=true`,`health.ok=true`。
当前 `health.summary` 为 43 对象、1 红、0 关键红;与 doctor 当前输出一致。

## 命令原文与退出码

```bash
$ git pull --ff-only
From github.com:CarterShi01/one-creator
   a2ae870..df3e725  master     -> origin/master
Updating a2ae870..df3e725
Fast-forward
 brain-mcp/projection/adapters/health.py            |  18 +++-
 .../001-dev-brief.md                               | 102 +++++++++++++++++++++
 2 files changed, 119 insertions(+), 1 deletion(-)
 create mode 100644 docs/handoff/2026-08-02-health-topology-regression/001-dev-brief.md
exit=0
```

```bash
$ python3 -c "
import sys; sys.path.insert(0,'brain-mcp')
import _paths, health as H
n = {str(c.get('name')) for c in H._resources()}
print('health 对象数:', len(n))
for m in ('core-host','windows-vps','cc-core','hermes-core'):
    print('  ', m, '在:', m in n)"
health 对象数: 43
   core-host 在: True
   windows-vps 在: True
   cc-core 在: True
   hermes-core 在: True
exit=0
```

```bash
$ python3 brain-mcp/projection/snapshot.py --selftest
snapshot selftest: 29 过 · 0 败
exit=0
```

```bash
$ python3 infra/infra-ops/doctor.py --selftest
== doctor selftest PASS ==
exit=0
```

```bash
$ docker compose up -d --force-recreate brain-mcp-orchestrator brain-mcp-cockpit-bot
Container oc-brain-mcp-cockpit-bot Recreated
Container oc-brain-mcp-orchestrator Recreated
Container oc-brain-mcp-cockpit-bot Started
Container oc-brain-mcp-orchestrator Started
exit=0
```

```bash
$ TS=$(tailscale ip -4)
$ curl -s http://$TS:8932/cockpit/snapshot | python3 -c "
import json,sys; d=json.load(sys.stdin)
print('health components:', len((d.get('health') or {}).get('components') or []))
print('health summary:', (d.get('health') or {}).get('summary'))
print('infra ok:', d['sources']['infra']['ok'], '| health ok:', d['sources']['health']['ok'])"
health components: 43
health summary: {'total': 43, 'red': 1, 'critical_red': 0}
infra ok: True | health ok: True
exit=0
```

```bash
$ python3 infra/infra-ops/doctor.py
✓ doctor: 43 对象 · 1 红(其中 0 关键)
exit=0
```

## 最小可诊断日志片段

无失败日志。

Compose 运行时仍有一个既有非阻塞 warning:

```text
The "N8N_ENCRYPTION_KEY" variable is not set. Defaulting to a blank string.
```

## 环境事实

- `tailscale ip -4` → `100.80.85.62`
- `brain-mcp-orchestrator` 重建后 `Up`,端口 `100.80.85.62:8932->8932/tcp`
- `brain-mcp-cockpit-bot` 重建后 `Up`,端口 `100.80.85.62:8933->8933/tcp`
- 当前唯一红项是非关键 `notebook` 备份超阈值;关键红项为 0。

## 阻塞 / 疑问(给 dev 的)

无。

## 结论上浮(关单时填)

- 已验证 health 的真相源应覆盖拓扑对象 43 个,不是只覆盖 components 34 个。
