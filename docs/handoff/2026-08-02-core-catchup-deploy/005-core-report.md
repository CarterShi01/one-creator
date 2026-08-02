---
ticket: 2026-08-02-core-catchup-deploy
seq: 005
side: core
status: done
---

# 核心机追平 v1.2.0 — 005 · core → dev

## 结论

已按 001 + 003 + 004 在核心机 `~/workspace/one-creator` 执行完成,并部署到运行容器。

本次执行中修掉 5 个实际问题:

- `selftest_bridge.py` 的 §11 测试块缩进错误。
- `active_runs()` 把真实 Hermes `t_...` card id 强转 `int`,导致 snapshot `runs` 源 fail;已改为保留原生 id 类型。
- `active_runs()` 原先走 3 次 `kb.list_tasks()` 构造完整 Task,`kanban.runs` 单源约 0.9s;已改直接 SQL metadata 投影,最终 snapshot 5 次 refresh 为 0.50-0.59s。
- `health.components()` 误投 `machines + hands + components` 共 43 个 Infra 对象;已收窄为 `infra/core/components.yaml` 的 34 个组件。
- `gen-portal-view.py` 不支持 dict 形状 `.oc-suggestions.json`;已支持 `{"suggestions":[...]}` / `{"items":[...]}`。

## §0 取证

```text
/home/claude-user/workspace/one-creator
=== project-learner ===
--- 现状 config.yaml ---
(无此键)
--- 上次安装前的备份 ---
(无备份/无此键)
=== cto ===
--- 现状 config.yaml ---
(无此键)
--- 上次安装前的备份 ---
(无备份/无此键)
=== ambient-officer ===
--- 现状 config.yaml ---
(无此键)
--- 上次安装前的备份 ---
(无备份/无此键)
=== researcher ===
--- 现状 config.yaml ---
(无此键)
--- 上次安装前的备份 ---
(无备份/无此键)
=== team-consult ===
--- 现状 config.yaml ---
(无此键)
--- 上次安装前的备份 ---
(无备份/无此键)
--- 准入清单现状 ---
(dumper/.state 不存在 → 可能已搬过)
brain-mcp/gate/.state/admission_keys.json 存在
```

## §1 准入清单

```text
Already up to date.
v1.2.0-4-g0aa9778
0aa9778 handoff(2026-08-02-core-catchup-deploy): 004 dev 更正路径 —— 是 ~/workspace/one-creator
e6b6b8c handoff(2026-08-02-core-catchup-deploy): 003 dev 更正 001 —— 容器内该用 venv 的 python
9c1bcc6 handoff(2026-08-02-core-catchup-deploy): 001+002 dev 一次性追平 9 张积压单
✓ 清单已在新位置,跳过搬运
keys 数: 2
清单路径: /home/claude-user/workspace/one-creator/brain-mcp/gate/.state/admission_keys.json
rc=0
✓ dumper/ 已不存在
```

## §2-§6 自测/物化

```text
snapshot selftest: 29 过 · 0 败
ingress selftest: 29 过 · 0 败
apply appliers selftest: 33 过 · 0 败
admission selftest: 10 过 · 0 败
declare_api selftest: 14 过 · 0 败
cockpit_routes --health-selftest: ok
selftest_mounts: 25 过 · 0 败
selftest_layering: 31/31 checks passed
doctor selftest: PASS
validate_carriers selftest: PASS
context contract is current
ADR validate: 84 份通过(14 条非阻塞建议)
selftest_doc_lifecycle: PASS
validate_roster: PASS
workitem declaration contract: PASS
context_read/context_resources: PASS
brain-mcp/run-selftests.sh: all green
```

说明:`snapshot selftest` 由 28 变 29,是本次新增了 “Run 支持 Hermes 字符串 card id” 防回归断言。

§3/§4/§5/§6 关键验收:

```text
health 条数: 43
含 freshness_hours 键: True
doctor crontab:
0 * * * * python3 /home/claude-user/workspace/one-creator/infra/infra-ops/doctor.py --no-alert >> /tmp/oc-doctor-refresh.log 2>&1
0 10 * * * python3 /home/claude-user/workspace/one-creator/infra/infra-ops/doctor.py >> /tmp/oc-doctor.log 2>&1

project-learner mcp_servers: 0
team-builder mcp_servers: 1
oc-gate-discipline: 0
portal 含 infra-manager: True
infra-manager SOUL 已物化

orchestrator infra RW=true
thin-brain infra RW=false

housekeeping_tick.py 已注册
tick boards: 20
records index count: 275
records outcomes: canceled/completed/failed
```

当前 doctor 仍有 1 个非关键红项:`notebook` 备份超过阈值;关键红项为 0,doctor rc=0。

## §7 Resources 面

```text
解释器: /opt/hermes/.venv/bin/python
mcp 版本: 1.26.0
FastMCP 有 .resource: True
register 返回: {'templates': 5, 'index': 'context://index', 'visibility': 'founder'}
    repo://{project}/{path} {'audience': ['user', 'assistant'], 'priority': 0.8}
    memory://global/{name} {'audience': ['assistant'], 'priority': 0.9}
    memory://project/{project} {'audience': ['assistant'], 'priority': 0.7}
    runlog://{project}/{entry} {'audience': ['assistant'], 'priority': 0.3}
    artifact://{workitem}/{artifact} {'audience': ['user', 'assistant'], 'priority': 0.8}
```

解释器取证:

```text
=== python3
   /opt/hermes/.venv/bin/python3
   有 mcp
   有 hermes_cli
   有 yaml
=== /opt/hermes/.venv/bin/python
   /opt/hermes/.venv/bin/python
   有 mcp
   有 hermes_cli
   有 yaml
```

## §8 统一验收

本机服务当前绑定在 Tailscale IP `100.80.85.62`,不是 `127.0.0.1`;所以验收用 TS 地址。`127.0.0.1:8932` 诊断为 `http_code=000`。

```text
keys 数: 2
rc=0
```

源状态表:

```text
areas          ok=True
board_graphs   ok=True
boards         ok=True
boards_detail  ok=True
cron           ok=True
focus          ok=True
goals          ok=True
health         ok=True
infra          ok=True
kanban         ok=True
memory         ok=True
notebook       ok=True
projects       ok=True
records        ok=True
runs           ok=True
team           ok=True
usage          ok=True
workitems      ok=True
源数: 18
health components: 34
```

```text
X-OC-Cache: miss
snapshot initial: 0.586s
refresh timings:
0.586634
0.521438
0.511498
0.537256
0.527703

oc-brain-mcp-orchestrator: CPU 0.15%, Mem 59.27MiB, PIDs 6
cockpit_routes.py process count: 0
doctor: 43 对象 · 1 红(其中 0 关键)
```

公网 `/mcp` 真 token smoke:

```text
https://mcp.enjoyapier.cloud/mcp → HTTP 200
not_401: True
smoke token 已撤销
active_keys_after_smoke: 2
```

## 非阻塞备注

- `install-team.sh` 过程中 `seo` 的两个 CC 插件安装失败提示仍是脚本软失败,不阻塞本次 core 部署。
- `marketingskills(skillkit)` 仍按脚本提示需要另跑,不在本次 core catchup 范围。
