---
ticket: 2026-07-28-core-deploy-merged
seq: 001
side: dev            # dev = Windows 开发机
---

# 合并部署单:一次做完积压的 6 张 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 为什么有这张单

核心机积了 **6 张待办**,其中 4 张要动运行栈、2 张要重物化。分开做会出两类问题:

1. **中间态无法诊断** —— 快照 12 个源里有几个红,你分不清是"落盘没播种"、"清单没搬"
   还是"容器没重建"。
2. **步骤会互相踩** —— 至少有一处硬冲突(见 §0)。

**本单不引入任何新改动**,只是把那 6 张的步骤排成一条不会互相踩的顺序,
并**修掉其中已经过时的命令**。

**基线**:`one-creator@514623c`(`git pull --ff-only` 后 `git log --oneline -1` 应看到它)。

### 被本单接管的 6 张(执行完请在各自单子里留一条 core-report 指向本单)

| 单子 | 它要什么 |
|---|---|
| `2026-07-27-cockpit-tunnel-outage` 003 | 递归根治:落盘 + crontab + 重启 |
| `2026-07-27-cockpit-freshness-refactor` 002 | 原地读实时/探测落盘:播种两份落盘 + 改 crontab |
| `2026-07-28-dumper-into-brain-mcp` 001 | dumper 并入 brain-mcp:**手动搬准入清单** + 挂载变更 |
| `2026-07-28-gate-removal` 001 | 门机制拆除:重生成 `.gen` + 重物化各手 |
| `2026-07-28-mcp-servers-wipe` 001 | 修 `mcp_servers: {}` 抹配置:**先取证** + 重物化 |
| `2026-07-28-cockpit-run-records` 001 | Run 回执:重建容器 + 注册 cron + 容器内自测 |

---

## 0. 三处硬冲突(本单存在的理由)

### ⚠️ 冲突 1:`mcp-servers-wipe` 的取证必须早于**任何** `install-team.sh`

`mcp-servers-wipe` 第 ① 步是读 `~/.hermes/profiles/<role>/config.yaml.bak-install`
取证,而 **`install-team.sh` 一跑就会覆盖这些 `.bak-install`**。
而 `gate-removal` 也要跑 `install-team.sh`。

→ **取证被排到 §1,在任何重物化之前。** 顺序反了,证据就永久没了。

### ⚠️ 冲突 2:两张单都要 `.gen` 重生成 + 重物化,不要跑两遍

`gate-removal` 与 `mcp-servers-wipe` 的第 ② 步几乎一样
(`gen-profiles.py` → `gen-team.sh` → `install-team.sh`)。

→ **合并成 §5 的一次**,中间插入 `mcp_servers` 的验证点。

### ⚠️ 冲突 3:`doctor` 的 crontab 频率,两张单说法不同

- `tunnel-outage` 003 写 `*/15 * * * *`
- `freshness-refactor` 把它改成 `0 * * * *`(每小时)—— **这个是最终值**

→ **以每小时为准**(`infra/system.yaml` 的声明已是这个),见 §4。
crontab 里若已有 `*/15` 那行,是**替换**不是新增。

---

## 0.5 🪦 三条已过时的命令:**别照旧单子敲**

`dumper/` 目录已在 `c820671` 整体并入 `brain-mcp/`,**目录已不存在**。
旧单子里这些命令会直接报"文件不存在":

| 旧单子里写的(❌ 别敲) | 现在应该敲(✅) |
|---|---|
| `python3 dumper/dump.py --selftest` | `python3 brain-mcp/projection/snapshot.py --selftest` |
| `python3 dumper/apply.py --selftest` | `python3 brain-mcp/intent/control/appliers.py --selftest` |
| `test "$(git rev-parse --short HEAD)" = "4e026c6"` | 基线已是 `514623c` |

本单下面给的命令**都已是新路径**,照本单敲即可。

---

## 1. 取证(不可逆动作之前,**先做**)

```bash
cd ~/one-creator          # 按核心机实际路径

# ── ①-a mcp_servers 被抹的取证 ★★ 必须在任何 install-team.sh 之前 ★★
for r in project-learner cto ambient-officer researcher team-consult; do
  echo "=== $r ==="
  echo "--- 现状 config.yaml ---"
  grep -A5 'mcp_servers' ~/.hermes/profiles/$r/config.yaml 2>/dev/null || echo '(无此键)'
  echo "--- 上次安装前的备份 ---"
  grep -A5 'mcp_servers' ~/.hermes/profiles/$r/config.yaml.bak-install 2>/dev/null || echo '(无备份/无此键)'
done 2>&1 | tee /tmp/oc-mcpwipe-evidence.txt

# ── ①-b 记录迁移前基线(用于后面比对,尤其准入 key 数)
ls -la dumper/.state/ 2>/dev/null || echo '(dumper/.state 不存在)'
python3 -c "
import sys; sys.path.insert(0,'dumper')
import admission
print('准入 keys 数(迁移前):', len(admission.export_public()['keys']))
" 2>/dev/null || echo '(读不到,记下这一点)'

curl -fsS http://127.0.0.1:8932/cockpit/snapshot 2>/dev/null \
  | python3 -c "import json,sys;d=json.load(sys.stdin);print('快照源数(迁移前):',len(d['sources']))" \
  || echo '(快照当前拿不到)'
```

> 请把 `/tmp/oc-mcpwipe-evidence.txt` 的内容贴进回报 —— 它决定 `mcp-servers-wipe`
> 是"设计如此、无事发生"还是"原本有 MCP 被抹了、更严重"。

---

## 2. 🔴 pull + 手动搬运行态清单(**这一步不做,公网所有手会 401**)

`dumper/.state/admission_keys.json` 是公网准入的活清单,它 **gitignored,`git pull` 不会帮你搬**。
而 `admission.py` 的清单路径是 `os.path.join(_HERE, ".state", ...)` —— **跟着模块走**。

模块搬了、文件没搬 ⇒ `export_public()` 返回空列表 ⇒ `GET /admission` 依然 **200**
⇒ **每一只手都拿 401**。

> **最坏的一种失败:不报错,只是谁都进不来。** 而 401 会让人去查自己的 token,查错方向。

```bash
git pull --ff-only
git log --oneline -1            # 应看到 514623c(或更新)

mkdir -p brain-mcp/gate/.state
mv dumper/.state/admission_keys.json brain-mcp/gate/.state/
# applied.json 不用搬 —— 死数据(load_state 只在已退役的 bus 流程里用)

# ★★ 立刻验证,过不了就别往下走 ★★
python3 -c "
import sys, os
sys.path.insert(0, 'brain-mcp')
import _paths, admission
d = admission.export_public()
print('keys 数:', len(d['keys']))
print('清单路径:', admission.DEFAULT_PATH)
raise SystemExit(0 if d['keys'] else 1)
"
echo "rc=$?   # 必须 0,且 keys 数与 §1 记录的一致"

rm -rf dumper                   # 确认上一步 rc=0 之后再删
```

---

## 3. 静态自检(不碰运行栈,全部应 rc=0)

```bash
python3 brain-mcp/projection/snapshot.py --selftest        ; echo "snapshot  rc=$?"
python3 brain-mcp/intent/control/appliers.py --selftest    ; echo "appliers  rc=$?"
python3 brain-mcp/gate/ingress.py --selftest               ; echo "ingress   rc=$?"
python3 brain-mcp/gate/admission.py --selftest             ; echo "admission rc=$?"
python3 brain-mcp/intent/control/declare_api.py --selftest ; echo "declare   rc=$?"
python3 brain-mcp/serve/cockpit_routes.py                  ; echo "routes    rc=$?"
python3 brain-mcp/serve/cockpit_routes.py --health-selftest # → 打印 ok
python3 brain-mcp/tests/selftest_mounts.py                 ; echo "mounts    rc=$?"
python3 brain-mcp/tests/selftest_layering.py               ; echo "layering  rc=$?"
python3 infra/ops/doctor.py --selftest                     ; echo "doctor    rc=$?"
```

> ⚠️ **不要跑 `team/team-ops/usage/sweep.py --selftest`** —— 它会调真的 `sweep()`,
> **推进真实游标、消费掉一次用量增量**。这是既有行为,不是本次引入的。

---

## 4. 播种两份落盘 + crontab(freshness 要求)

不做这一步,面板的**体检 / 基建 / 用量**三块会显示"拿不到" ——
那是**设计内的降级**(拿不到就说拿不到,不拿空值冒充健康),但没必要吓自己。

```bash
# ── ① 体检落盘
python3 infra/ops/doctor.py --no-alert
python3 -c "
import json
r = json.load(open('infra/.state/health.json'))['results']
print('health 条数:', len(r))
print('含 freshness_hours 键:', 'freshness_hours' in next(iter(r.values())))
"

# ── ② 用量落盘(首次必须手动跑一次,否则要等次日 09:45 那班 cron)
docker exec oc-hermes-agent python3 /one-creator/team/team-ops/usage/sweep.py
ls -la hermes-home/projects/one-creator/usage-sweep-state.json

# ── ③ crontab:doctor 两行
crontab -l | grep doctor          # 先看现状
crontab -e
```

crontab 目标状态(**两行**):

```
0 * * * *    python3 <repo>/infra/ops/doctor.py --no-alert >> /tmp/oc-doctor-refresh.log 2>&1
0 10 * * *   python3 <repo>/infra/ops/doctor.py            >> /tmp/oc-doctor.log 2>&1
```

> ★ 若已存在 `*/15 * * * * ... doctor.py --no-alert` 那行,**是替换它,不是新增**。
> 两行都留着的话每 15 分钟还会跑一次,白烧 CPU,也不符合"降到每小时"的决策。
> doctor 查的全是慢变量(容器在不在、cron 在不在、备份多久前),秒级实时零意义;
> 容器级故障本应由 restart policy 兜底 —— **doctor 是低频体检,不是监控**。

```bash
crontab -l | grep doctor          # 改完再看一遍,确认没有 */15
```

---

## 5. 重生成 `.gen` + 重物化各手(gate-removal + mcp-servers-wipe 合并成一次)

> 前置:§1 的取证**已经做完**。没做就回去做,`install-team.sh` 一跑证据就没了。

```bash
# ── ① 重生成
python3 team/materialize/compile/hermes/gen-profiles.py
bash    team/materialize/compile/views/gen-team.sh      # 内含 gen-roster-view + gen-portal-view

# ── ② 验 mcp_servers 修复(在物化之前验生成物)
grep -c 'mcp_servers' team/.gen/profiles/project-learner/config.overrides.yaml   # 预期 0
grep -c 'mcp_servers' team/.gen/profiles/team-builder/config.overrides.yaml      # 预期 ≥1(对照组)

# ── ③ 验门机制已拆干净
git grep -n '硬门' -- team/.gen | grep -v 'mongolist\|ruthless-vc\|team-builder\|workflow-builder' || echo '  ✓ 无残留'
git grep -n 'gate-discipline' -- team/.gen || echo '  ✓ 无 gate-discipline'

# ── ④ 物化到各 CC 手
bash team/materialize/install/install-team.sh
grep -c 'oc-gate-discipline' ~/.claude/settings.json    # 预期 0

# ── ⑤ Codex 侧重 apply
OC_CODEX_HOME=<staging> bash team/materialize/compile/codex/apply.sh
#    再把 staging 的 AGENTS.md + agents/*.toml ship 到盒子 CODEX_HOME
```

> `.gen` 的 diff 会比预期大 —— 那是**既有漂移**(`TEAM.md` 记 33 角色、实际 38),
> 不是本次引入的。这也正是为什么要在核心机做:开发机重生成会抹掉
> **18 条 reflux 候选**与 **26 条 suggestions**。

---

## 6. ★ 重建容器(需创始人点头,会短暂中断面板)

**必须 `up -d --force-recreate`,不能 `restart`** —— 两个理由:

1. `dumper` 迁移把两个服务的 `./dumper:ro` 挂载删了,**挂载变更 restart 不生效**;
2. run-records 的长驻 Python 进程要重新 import Records/egress 新代码。

```bash
docker compose up -d --force-recreate hermes-agent brain-mcp brain-mcp-orchestrator
docker compose ps | grep -E 'hermes-agent|brain-mcp'
```

---

## 7. 容器内自测(真 Hermes vendor 环境,dev 侧跑不了这些)

```bash
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_run_outcomes.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_housekeeping_records.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_records.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_runs_projection.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/projection/snapshot.py --selftest

# gate-removal 要求补跑的四个(dev 侧无 hermes_cli,SKIP 是正常的)
python3 brain-mcp/tests/selftest.py
python3 brain-mcp/tests/selftest_team.py
python3 brain-mcp/tests/selftest_planreq.py
python3 brain-mcp/tests/selftest_projector.py

# 全套门(核心机这一条最有价值)
bash brain-mcp/run-selftests.sh ; echo "全套 rc=$?"
```

---

## 8. 注册 run-records 的 cron + 首次同步

```bash
# 查重后只注册一次。jobs.json 是运行态权威,随 hermes-home 自己的 git 备份
if ! grep -q 'housekeeping_tick.py' hermes-home/cron/jobs.json; then
  docker exec oc-hermes-agent hermes cron create \
    --schedule '*/5 * * * *' --no-agent \
    --script 'python3 /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py'
fi

# 立即手跑一次全板同步,同时验返回形状
docker exec oc-hermes-agent python3 \
  /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py \
  | tee /tmp/cockpit-run-records-sync.json
python3 - <<'PY'
import json
d=json.load(open('/tmp/cockpit-run-records-sync.json', encoding='utf-8'))
assert d['count'] >= 1, d
assert all('records' in b and b['records']['ok'] for b in d['boards']), d
print({'boards': d['count'], 'records': [b['records'] for b in d['boards']]})
PY

# 索引必须每行都是 metadata-only JSON
python3 - <<'PY'
import json, pathlib
p=pathlib.Path('hermes-home/memories/records/index.jsonl')
rows=[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
allowed={'schema_version','receipt_id','type','timestamp','actor','target_refs','outcome','evidence_refs','memory_ref'}
assert rows and all(set(r) <= allowed for r in rows), (len(rows), rows[-1] if rows else None)
assert all(not ({'summary','result','error','metadata','body'} & set(r)) for r in rows)
print({'count': len(rows), 'run_outcomes': sorted({r['outcome'] for r in rows if r['type']=='run'})})
PY

grep -n 'housekeeping_tick.py' hermes-home/cron/jobs.json
```

> ⚠️ 首次同步会回填历史 closed runs,按稳定 `run:<board>:<run_id>` 幂等,重复跑不重复写。
> **不要删或手改 `index.jsonl`** —— 损坏行会让整源 fail-closed。
> **不要把 `hermes-home/cron/jobs.json` 提交进 one-creator**(它属 hermes-home 独立 git)。

---

## 9. 统一验收

```bash
TS=$(tailscale ip -4)

# ── ① 准入清单非空(最要紧)—— 【200 但 keys 为空】算失败,不算成功
curl -s http://127.0.0.1:8932/admission | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('keys 数:', len(d.get('keys') or []))
raise SystemExit(0 if d.get('keys') else 1)"
echo "rc=$?"

# ── ② 快照:各源状态 + 耗时
time curl -s http://$TS:8932/cockpit/snapshot | python3 -c "
import json, sys
d = json.load(sys.stdin)
for k, v in sorted(d['sources'].items()):
    print(f\"{k:10} ok={v['ok']}  {(v['error'] or '')[:60]}\")
print('源数:', len(d['sources']))
print('health components:', len((d.get('health') or {}).get('components') or []))
print('records ok:', (d['sources'].get('records') or {}).get('ok'))
"

# ── ③ 缓存恒 miss(TTL 已默认关)+ 构建耗时
curl -s -D- -o /dev/null http://127.0.0.1:8932/cockpit/snapshot | grep -i x-oc-cache
for i in 1 2 3 4 5; do
  curl -s -o /dev/null -w '%{time_total}\n' "http://127.0.0.1:8932/cockpit/snapshot?refresh=1"
done

# ── ④ 递归事故的收尾:进程数回到正常量级
docker stats --no-stream oc-brain-mcp-orchestrator
ps aux | grep -c '[c]ockpit_routes.py'      # 预期 0(不该有常驻的)

# ── ⑤ doctor 全量
python3 infra/ops/doctor.py --no-alert | tail -5
```

### 怎么算成功

- [ ] §2 的准入验证 `rc=0`,keys 数与 §1 记录一致
- [ ] §3 十项静态自检全 rc=0
- [ ] §4 `health.json` 含 `freshness_hours` 键;`usage-sweep-state.json` 已生成
- [ ] §4 `crontab -l | grep doctor` 只有 `0 * * * *` 与 `0 10 * * *`,**没有 `*/15`**
- [ ] §5 `project-learner` 的 `mcp_servers` grep = **0**,`team-builder` ≥ **1**
- [ ] §5 `.gen` 里无 `gate-discipline`;`~/.claude/settings.json` 的 `oc-gate-discipline` = **0**
- [ ] §6 三个容器 Up
- [ ] §7 容器内五项 + `run-selftests.sh` 全绿
- [ ] §8 手工 tick `count>=1`、每板 `records.ok=true`;`index.jsonl` 只含 allowlist 字段
- [ ] §9 ① keys **非空**;② 各源 `ok=true`、`health components` = 37;
      ③ `X-OC-Cache` 恒 `miss`、耗时中位数 **< 1s**;④ PIDs 正常、无常驻 cockpit_routes
- [ ] **拿真 token 实调一次 `https://mcp.enjoyapier.cloud/mcp`,不是 401**
- [ ] **一致性验收**:改一次 `goal/core/focus.yaml` 或 complete 一张卡 →
      下一次面板轮询(≤120s)看到新值,不再有"20 秒内还是旧的"那个窗口

> `health components` 是 **37** 不是 38 —— `host-cron-bus-sync` 已删(bus 退役后
> 那条 check 永远红,而**一个永远红、红得没意义的指标会训练人忽略所有红**)。

## 怎么算失败(以及失败时请额外贴什么)

| 现象 | 多半是 | 请额外贴 |
|---|---|---|
| `GET /admission` 返回 `{"keys":[]}` | §2 没做或做错 | `ls -la brain-mcp/gate/.state/` + §2 验证块完整输出 |
| 手拿 401 | 同上 | 同上(**别去查手的 token,方向是错的**) |
| `ModuleNotFoundError` | 某模块 `import _paths` 引导没生效 | 完整栈 |
| 某个源 `ok=false` | health/infra → §4① 没跑;usage → §4② 没跑;records → §8 没跑 | 该源 `error` 全文 |
| 快照耗时 > 1s | 见下方逐源打点 | 5 次完整耗时 + 打点输出 |
| `.gen` diff 巨大 | 既有漂移,不是本次引入 | 只贴 `git diff --stat team/.gen` |

逐源打点(只在耗时超标时跑):

```bash
python3 -c "
import sys, time
sys.path.insert(0, 'brain-mcp')
import _paths
from adapters import kanban, memory, notebook, projects, team, focus, health, infra, usage, records
for n, f in [('kanban', lambda: kanban.digest()), ('memory', memory.index),
             ('notebook', notebook.index), ('projects', projects.index),
             ('team', team.roster), ('focus', focus.read),
             ('health', health.components), ('infra', infra.buckets),
             ('usage', usage.read), ('records', records.index)]:
    t = time.time()
    try:
        f(); print(n, round(time.time() - t, 3), 's')
    except Exception as e:
        print(n, round(time.time() - t, 3), 's  FAILED', type(e).__name__)
"
```

> **不要用"加回缓存"掩盖耗时超标** —— 那会把 freshness 重构的前提整个推翻。
> 首要嫌疑是 `memory`/`notebook`(扫目录,成本随文件数增长)。

---

## 10. 已知风险 / 不可逆动作

1. 🔴 **§2 的手动搬运是本次唯一会"静默炸"的地方** —— 不报错,只是谁都进不来。
2. 🔴 **§1 的取证必须早于 §5 的 `install-team.sh`** —— 跑了就永久没证据了。
3. ★ §6 重建容器会短暂中断面板 —— 需创始人点头。
4. `rm -rf dumper` 之前务必确认 §2 的验证 `rc=0`。
5. **Tailscale ACL 至今没收窄** —— 现在能通是因为 tailnet 默认全通。
   这是独立的安全待办,不在本单范围。
6. 日志/回报里 token、cookie、`.env` 全文**一律打码**;已泄漏的**先轮换再说**。
7. 回滚:各单可独立 `git revert`(`gate-removal`=`4d64897`,`mcp-servers-wipe`=`79ec84c`,
   `dumper 迁移`=`c820671`)。⚠️ revert 迁移后**准入清单要手动搬回 `dumper/.state/`**。

---

## 11. 回报怎么写

在**本单**里回一条 `002-core-report.md`(带 `status:`),然后**在那 6 张单子里各留一条
指向本单的 core-report**,把它们关掉 —— 否则轮次判定(`ls | sort | tail -1`)会一直
显示球在核心机。

必贴:
- §1 的 `/tmp/oc-mcpwipe-evidence.txt` 内容
- §2 验证块的 keys 数(迁移前 vs 迁移后)
- §9 ② 的各源状态表 + ③ 的 5 次耗时
- 任何 `✗` 开头的自检行(它们自带原因)
