---
ticket: 2026-08-02-health-topology-regression
seq: 001
side: dev
---

# health 拓扑面掉了 5 台机器 + 4 只手 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。**
>
> 为什么开新单而不是续 `2026-08-02-core-catchup-deploy`:那张单的 005 已写
> `status: done`,**关闭是粘性的**(handoff/README §3)—— 上线后发现的回归要开新单。

## 一句话

**是我写错了验收判据,不是你改错了代码。** 请把一个文件的一行改回来 + 重建两个容器,
总共两分钟。

## 发生了什么

`2026-08-02-core-catchup-deploy/001-dev-brief.md` 的成功判据里我写了
「`health components` = **34**」。那个数字是我从 `infra/core/components.yaml` 的行数
**推**出来的,**没有核对代码运行时实际发出什么**(43)。

于是 core 尽责地把代码改成匹配我的数字:

```diff
# brain-mcp/projection/adapters/health.py:44
- return _repo.infra_api().resources()     # machines + hands + components = 43
+ return _repo.infra_api().components()    # 34
```

后果是这 9 个对象掉出了 `health.components()` 与 `health.summary()`:

```
5 台机器  beijing-public-host · core-host · l3-host · windows-dev · windows-vps
4 只手    cc-core · hermes-core · codex-windows-dev · codex-windows-vps
```

**doctor 照常检它们(43 对象),但一台机器红了,`health.summary` 的红计数不会动。**
它们在**基建频道仍然可见**(`infra_view` 覆盖 43,已实测),所以不是"看不见" ——
是那个「系统健康吗」的一眼判断不再包含机器与手。

为什么应该是 43:`adapters/infra.py` 的模块 docstring 写明两个组织维度的分工
(ADR 0068 §6)—— **health 投拓扑视角(layer,给 doctor/恢复)**,infra 投产能视角
(category×domain,给 cockpit)。机器与手就是拓扑的一部分。

## 请 core 执行

```bash
cd ~/workspace/one-creator || { echo "🔴 路径不对"; exit 1; }
git pull --ff-only
git log --oneline -1                       # 应看到 fix(projection): health 投拓扑视角…

# 验一下再重建
python3 -c "
import sys; sys.path.insert(0,'brain-mcp')
import _paths, health as H
n = {str(c.get('name')) for c in H._resources()}
print('health 对象数:', len(n))
for m in ('core-host','windows-vps','cc-core','hermes-core'):
    print('  ', m, '在:', m in n)"

python3 brain-mcp/projection/snapshot.py --selftest      # 29 过 0 败
python3 infra/infra-ops/doctor.py --selftest             # PASS

docker compose up -d --force-recreate brain-mcp-orchestrator brain-mcp-cockpit-bot
sleep 6
TS=$(tailscale ip -4)
curl -s http://$TS:8932/cockpit/snapshot | python3 -c "
import json,sys; d=json.load(sys.stdin)
print('health components:', len((d.get('health') or {}).get('components') or []))
print('health summary:', (d.get('health') or {}).get('summary'))
print('infra ok:', d['sources']['infra']['ok'], '| health ok:', d['sources']['health']['ok'])"
```

## 怎么算成功

- `health 对象数: 43`,四台点名的机器/手都 `在: True`
- `snapshot --selftest` = **29 过 0 败**;`doctor --selftest` PASS
- 快照里 **`health components: 43`**、`health.ok=true`、`infra.ok=true`
- `health summary` 的红数与 doctor 的红数对得上(当前应是 1 非关键红:notebook 备份超阈值)

## 怎么算失败

| 现象 | 请贴 |
|---|---|
| `health 对象数` 仍是 34 | `git log --oneline -3` + 那段 python 的完整输出(多半是没拉到) |
| `sources.health.ok=false` | 该源 `error` 全文 + `ls -la infra/.state/health.json` |
| `snapshot --selftest` 非 29/0 | 失败那一行 |

## 已知风险 / 不可逆动作

- **不可逆动作:无。** 只改一个函数的返回源,`git revert` 可回。
- 重建两个容器会**短暂中断面板**(几秒)。`brain-mcp`(:8930,手面)不动,在飞的手不受影响。
- 本次不碰 `.gen`、不跑 `install-team.sh`、不动 crontab、不动准入清单。

## 上浮

这条已经在 `2026-08-02-core-catchup-deploy/002-dev-brief.md` 的上浮清单里写过了
(「部署判据里不该硬编码可变数字」),现在它自己撞了一次 —— 说明写在流水里不够。
**dev 侧认领**:把它落成一条真规矩(判据引用真相源而不是抄数字),不占你时间。
