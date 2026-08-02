---
ticket: 2026-08-02-core-catchup-deploy
seq: 001
side: dev
---

# 核心机一次性追平(07-27 → v1.2.0)— 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 为什么有这张单

**积压了 9 张单,没有任何一张收到过执行回执。** 更要命的是里面有三类坑:

1. **命令已经死了。** `dumper/` 在 `c820671` 整体并入 `brain-mcp/`;
   **`infra/ops/doctor.py` 在 `39246c3` 搬到了 `infra/infra-ops/doctor.py`** ——
   而有四张单(含上一张合并单 `2026-07-28-core-deploy-merged`)让你把旧路径写进 crontab。
   照旧单敲会装出一个指向不存在文件的定时任务,而且**不报错,只是永远不刷新**。
2. **判据已经过时。** 旧单说 health 组件 38、上一张合并单说 37,**实际是 34**。
   照旧单验收会误判成失败。
3. **上一张合并单本身也过期了** —— 它的基线 `514623c` 距今 **58 个提交**,
   且它只覆盖 6 张,不含 infra-manager、WorkItem 执行模型、行动面、以及 v1.2.0。

**本单接管全部 9 张**(逐张处置见 `002-dev-brief.md`),命令**全部在开发机逐条验过**。

### 🔴 最重要的一句:核心机现在在哪,没人知道

唯一确凿的时间点是 `2026-07-27-cockpit-tunnel-outage/002-core-report.md` —— core 在那里
提交了 `27f9686`。**从那之后 83 个提交,零回执。** 期间哪些步骤做过、哪些没做,
dev 侧无从判断。

**所以本单全程幂等:每一步都是「先查现状 → 需要才做 → 立刻验证」。**
已经做过的步骤会自己跳过,不会重复执行,也不会因为"已经是目标状态"而报错。
**请按顺序走完,不要挑着做** —— 顺序本身在防三处硬冲突(见 §0 注)。

## 基线

```
one-creator   master HEAD = b421c0b     (= v1.2.0 + snapshot 断言修正一笔)
              git describe → v1.2.0-1-gb421c0b
oc-cockpit    本单**不动**。infra-manager 那半需要 oc-cockpit@045f3cb,
              但必须 **Core 先、Cockpit 后**,见 §7 末尾。
```

---

## §0 取证 —— 必须最先,且必须在任何 `install-team.sh` 之前

> **三处硬冲突里最不可逆的一处**:`~/.hermes/profiles/<role>/config.yaml.bak-install`
> 是判断「`mcp_servers` 到底是被抹了还是本来就没有」的唯一证据,
> 而 **`install-team.sh` 一跑就覆盖它**。§4 会跑 `install-team.sh`。
> **顺序反了,证据永久消失。**

```bash
cd ~/one-creator          # ← 按核心机实际路径;旧单里 ~/workspace/one-creator 与 ~/one-creator 混用过

for r in project-learner cto ambient-officer researcher team-consult; do
  echo "=== $r ==="
  echo "--- 现状 config.yaml ---"
  grep -A5 'mcp_servers' ~/.hermes/profiles/$r/config.yaml 2>/dev/null || echo '(无此键)'
  echo "--- 上次安装前的备份 ---"
  grep -A5 'mcp_servers' ~/.hermes/profiles/$r/config.yaml.bak-install 2>/dev/null || echo '(无备份/无此键)'
done 2>&1 | tee /tmp/oc-mcpwipe-evidence.txt

# 迁移前基线,用于 §1 比对
echo "--- 准入清单现状 ---"
ls -la dumper/.state/ 2>/dev/null            || echo '(dumper/.state 不存在 → 可能已搬过)'
ls -la brain-mcp/gate/.state/ 2>/dev/null    || echo '(brain-mcp/gate/.state 不存在 → 尚未搬)'
```

> 请把 `/tmp/oc-mcpwipe-evidence.txt` 全文贴进回报 —— 它决定 mcp-servers-wipe 是
> "设计如此、无事发生"还是"原本有 MCP 被抹了"。

---

## §1 pull + 准入清单手搬(幂等)

> `brain-mcp/gate/.state/admission_keys.json` 是公网准入的**活清单**,
> 被 `brain-mcp/.gitignore:7` 的 `.state/` 忽略 —— **`git pull` 不会帮你搬**。
>
> 🔴 **这是全单唯一会「静默炸」的地方**:模块搬了、文件没搬 ⇒ `export_public()` 返回空
> ⇒ `GET /admission` **依然 200** ⇒ **每一只手都拿 401**。
> 不报错、只是谁都进不来 —— 而 401 会把人引去查 token,方向是错的。

```bash
git pull --ff-only
git describe --tags                     # 期望 v1.2.0-1-gb421c0b(或更新)
git log --oneline -3

# ── 幂等搬运:已经搬过就跳过
if [ -f brain-mcp/gate/.state/admission_keys.json ]; then
  echo "✓ 清单已在新位置,跳过搬运"
elif [ -f dumper/.state/admission_keys.json ]; then
  mkdir -p brain-mcp/gate/.state
  mv dumper/.state/admission_keys.json brain-mcp/gate/.state/
  echo "✓ 已搬运"
else
  echo "🔴 两处都没有清单 —— 停,别往下走,先贴出这一行给 dev"
fi

# ── 立刻验证,过不了就别往下走
python3 -c "
import sys; sys.path.insert(0,'brain-mcp')
import _paths, admission
d = admission.export_public()
print('keys 数:', len(d['keys']))
print('清单路径:', admission.DEFAULT_PATH)
raise SystemExit(0 if d['keys'] else 1)"
echo "rc=$?   # 必须 0"

# ── 确认 rc=0 之后才删
[ -d dumper ] && echo "dumper/ 仍在,确认上面 rc=0 后执行:rm -rf dumper" || echo "✓ dumper/ 已不存在"
```

---

## §2 静态门(不碰运行栈,全部应 rc=0)

> **路径全是新的**,旧单里的 `dumper/dump.py`、`dumper/apply.py`、`infra/ops/doctor.py` 都已死。

```bash
python3 brain-mcp/projection/snapshot.py --selftest        ; echo "snapshot  rc=$?"
python3 brain-mcp/intent/control/appliers.py --selftest    ; echo "appliers  rc=$?"
python3 brain-mcp/gate/ingress.py --selftest               ; echo "ingress   rc=$?"
python3 brain-mcp/gate/admission.py --selftest             ; echo "admission rc=$?"
python3 brain-mcp/intent/control/declare_api.py --selftest ; echo "declare   rc=$?"
python3 brain-mcp/serve/cockpit_routes.py --health-selftest; echo "health    rc=$?"
python3 brain-mcp/tests/selftest_mounts.py                 ; echo "mounts    rc=$?"
python3 brain-mcp/tests/selftest_layering.py               ; echo "layering  rc=$?"
python3 infra/infra-ops/doctor.py --selftest               ; echo "doctor    rc=$?"   # ★ 新路径

# ADR 0085(v1.2.0)那批
python3 context/context-ops/validate_carriers.py --selftest ; echo "carriers  rc=$?"
python3 context/materialize/compile/gen-contracts.py --check; echo "contract  rc=$?"
python3 context/context-ops/validate-adr.py docs/adr        ; echo "adr       rc=$?"
python3 context/context-ops/selftest_doc_lifecycle.py       ; echo "lifecycle rc=$?"
python3 team/materialize/model/validate_roster.py           ; echo "roster    rc=$?"
python3 workitem/workitem-ops/validate_workitems.py         ; echo "workitem  rc=$?"
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_read.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_resources.py
```

> `snapshot --selftest` 现在应是 **28 过 0 败**。若你看到 27 过 1 败,说明没拉到 `b421c0b`
> —— 那条断言的源清单漏了 `boards_detail`/`cron`,已在本次修掉。

---

## §3 落盘播种 + crontab(★ doctor 路径已变)

不做这一步,面板的**体检 / 基建 / 用量**三块会显示"拿不到" —— 那是设计内的降级
(拿不到就说拿不到,不拿空值冒充健康),但没必要吓自己。

```bash
# ── ① 体检落盘(★ infra/infra-ops/,不是 infra/ops/)
python3 infra/infra-ops/doctor.py --no-alert
python3 -c "
import json
r = json.load(open('infra/.state/health.json'))['results']
print('health 条数:', len(r))
print('含 freshness_hours 键:', 'freshness_hours' in next(iter(r.values())))"

# ── ② 用量落盘(首次必须手动跑,否则等次日 09:45 那班 cron)
docker exec oc-hermes-agent python3 /one-creator/team/team-ops/usage/sweep.py
ls -la hermes-home/projects/one-creator/usage-sweep-state.json

# ── ③ crontab:先看现状
crontab -l | grep -n doctor || echo '(当前无 doctor 行)'
```

crontab 目标状态(**两行,且路径是 `infra-ops`**):

```
0 * * * *    python3 <repo>/infra/infra-ops/doctor.py --no-alert >> /tmp/oc-doctor-refresh.log 2>&1
0 10 * * *   python3 <repo>/infra/infra-ops/doctor.py            >> /tmp/oc-doctor.log 2>&1
```

> ★ 三件事一起处理:
> ① 若已有 `*/15 * * * * ... --no-alert`,**替换**它不是新增(doctor 查的全是慢变量,
>    秒级实时零意义;容器级故障本应由 restart policy 兜底 —— doctor 是低频体检不是监控)。
> ② 若已有的行写的是 **`infra/ops/doctor.py`**,那是死路径,**必须改成 `infra/infra-ops/`**。
> ③ 改完再 `crontab -l | grep doctor` 看一遍。

> ⚠️ **不要跑 `team/team-ops/usage/sweep.py --selftest`** —— 它会调真 `sweep()`,
> 推进真实游标、消费掉一次用量增量。这是既有行为,不是本次引入的。

---

## §4 `.gen` 重生成 + 重物化(gate-removal + mcp-servers-wipe 合并成一次)

> 前置:**§0 的取证已经做完**。没做就回去做。

```bash
# ── ① 重生成
python3 team/materialize/compile/hermes/gen-profiles.py
bash    team/materialize/compile/views/gen-team.sh

# ── ② 验 mcp_servers 修复(在物化之前验生成物)
grep -c 'mcp_servers' team/.gen/profiles/project-learner/config.overrides.yaml   # 预期 0
grep -c 'mcp_servers' team/.gen/profiles/team-builder/config.overrides.yaml      # 预期 ≥1(对照组)

# ── ③ 验门机制已拆干净
git grep -n '硬门' -- team/.gen | grep -v 'mongolist\|ruthless-vc\|team-builder\|workflow-builder' || echo '  ✓ 无残留'
git grep -n 'gate-discipline' -- team/.gen || echo '  ✓ 无 gate-discipline'

# ── ④ 物化到各 CC 手
bash team/materialize/install/install-team.sh
grep -c 'oc-gate-discipline' ~/.claude/settings.json    # 预期 0

# ── ⑤ 验 infra-manager 已物化(2026-07-29-infra-manager 那张单)
python3 -c "
import json; d=json.load(open('team/.gen/portal.json',encoding='utf-8'))
names=[r.get('name') for r in (d.get('roles') or d.get('portal') or [])] if isinstance(d,(dict,)) else []
print('portal 含 infra-manager:', 'infra-manager' in str(d))"
ls ~/.hermes/profiles/infra-manager/SOUL.md 2>/dev/null && echo '  ✓ SOUL 已物化' || echo '  ✗ 未物化'

# ── ⑥ Codex 侧重 apply
OC_CODEX_HOME=<staging> bash team/materialize/compile/codex/apply.sh
#    再把 staging 的 AGENTS.md + agents/*.toml ship 到盒子 CODEX_HOME
```

> `.gen` 的 diff 会比预期大 —— 那是**既有漂移**,不是本次引入的。这也正是为什么要在核心机做:
> 开发机重生成会抹掉 **18 条 reflux 候选**与 **26 条 suggestions**。

---

## §5 ★ 重建容器(需创始人点头,会短暂中断面板)

**必须 `up -d --force-recreate`,不能 `restart`** —— 三个理由,任一都足够:

1. dumper 迁移把两个服务的 `./dumper:ro` 挂载删了,**挂载变更 restart 不生效**;
2. infra-manager 把 orchestrator 的 `/one-creator/infra` 从 **ro 改 rw**,同上;
3. run-records 与 v1.2.0 的长驻 Python 进程要重新 import 新代码。

```bash
docker compose up -d --force-recreate hermes-agent brain-mcp brain-mcp-orchestrator brain-mcp-cockpit-bot
sleep 8
docker compose ps | grep -E 'hermes-agent|brain-mcp'

# 验挂载提权到位(infra-manager 那张单的核心判据)
docker inspect oc-brain-mcp-orchestrator -f '{{range .Mounts}}{{if eq .Destination "/one-creator/infra"}}orchestrator infra RW={{.RW}}{{end}}{{end}}'
docker inspect oc-brain-mcp             -f '{{range .Mounts}}{{if eq .Destination "/one-creator/infra"}}thin-brain infra RW={{.RW}}{{end}}{{end}}'
# 期望依次:orchestrator RW=true / thin-brain RW=false
```

---

## §6 容器内自测 + run-records cron

```bash
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_run_outcomes.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_housekeeping_records.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_records.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_runs_projection.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/projection/snapshot.py --selftest
bash brain-mcp/run-selftests.sh ; echo "全套 rc=$?"

# ── 查重后只注册一次
if ! grep -q 'housekeeping_tick.py' hermes-home/cron/jobs.json; then
  docker exec oc-hermes-agent hermes cron create \
    --schedule '*/5 * * * *' --no-agent \
    --script 'python3 /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py'
fi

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

python3 - <<'PY'
import json, pathlib
p=pathlib.Path('hermes-home/memories/records/index.jsonl')
rows=[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
allowed={'schema_version','receipt_id','type','timestamp','actor','target_refs','outcome','evidence_refs','memory_ref'}
assert rows and all(set(r) <= allowed for r in rows), (len(rows), rows[-1] if rows else None)
assert all(not ({'summary','result','error','metadata','body'} & set(r)) for r in rows)
print({'count': len(rows), 'run_outcomes': sorted({r['outcome'] for r in rows if r['type']=='run'})})
PY
```

> ⚠️ 首次同步会回填每板最多 2000 条历史 closed runs,按 `run:<board>:<run_id>` 幂等,重复跑不重复写。
> **不要删或手改 `index.jsonl`** —— 损坏行会让整源 fail-closed。
> **不要把 `hermes-home/cron/jobs.json` 提交进 one-creator**(它属 hermes-home 独立 git)。

---

## §7 ★ v1.2.0 的 Resources 面 —— 全单唯一没在开发机验过的代码

`mcp` 包不在 Windows 开发机上,`brain-mcp/intent/serve/context_resources_api.py` 的
FastMCP 调用形状只能按官方文档写。**这一步直接命中那个未知。**

风险面**只有两个容器**:`brain-mcp-orchestrator`(:8932)与 `brain-mcp-cockpit-bot`(:8933)。
`brain-mcp`(:8930,手面)**不注册 Resources**,即使这里炸,在飞的手不受影响。

```bash
docker compose exec brain-mcp-orchestrator python3 - <<'PY'
import sys; sys.path.insert(0, "/one-creator/brain-mcp")
import _paths
from importlib.metadata import version
from mcp.server.fastmcp import FastMCP
import context_resources_api, context_resources

print("mcp 版本:", version("mcp"))
print("FastMCP 有 .resource:", hasattr(FastMCP, "resource"))

m = FastMCP("probe")
async def io(fn, *a, **k): return fn(*a, **k)
info = context_resources_api.register(
    m, io=io, principal="founder", role="cockpit",
    resources=context_resources.ContextResources("founder", "cockpit"),
    cockpit_principals={"founder"})
print("register 返回:", info)
for t in context_resources.templates():
    print("   ", t["uriTemplate"], t["annotations"])
PY
```

**设计上是 fail-loud**:FastMCP 若没有 `.resource`,`register()` 会抛,那两个容器起不来。
有一个显式逃生阀 `OC_MCP_ALLOW_NO_RESOURCES=1`,**但别拿它把服务顶起来就完事** ——
若用了请在回报里写明,那意味着 mcp 版本要升。

> **Cockpit 侧本单不动。** infra-manager 需要 `oc-cockpit@045f3cb`,
> 部署顺序恒为 **Core 先、Cockpit 后**(旧 Core 不认识 `infra-manager/manage`,
> 新 Cockpit 先上会返回 `profile_not_allowed`)。等本单绿了再按既有 release 流程发 Cockpit。

---

## §8 统一验收

```bash
TS=$(tailscale ip -4)

# ① 准入清单非空(最要紧)——【200 但 keys 为空】算失败
curl -s http://127.0.0.1:8932/admission | python3 -c "
import sys, json
d = json.load(sys.stdin); print('keys 数:', len(d.get('keys') or []))
raise SystemExit(0 if d.get('keys') else 1)"
echo "rc=$?"

# ② 快照各源
time curl -s http://$TS:8932/cockpit/snapshot | python3 -c "
import json, sys
d = json.load(sys.stdin)
for k, v in sorted(d['sources'].items()):
    print(f\"{k:14} ok={v['ok']}  {(v['error'] or '')[:60]}\")
print('源数:', len(d['sources']))
print('health components:', len((d.get('health') or {}).get('components') or []))"

# ③ 缓存恒 miss + 耗时
curl -s -D- -o /dev/null http://127.0.0.1:8932/cockpit/snapshot | grep -i x-oc-cache
for i in 1 2 3 4 5; do
  curl -s -o /dev/null -w '%{time_total}\n' "http://127.0.0.1:8932/cockpit/snapshot?refresh=1"
done

# ④ 递归事故收尾:进程数正常
docker stats --no-stream oc-brain-mcp-orchestrator
ps aux | grep -c '[c]ockpit_routes.py'      # 预期 0

# ⑤ doctor 全量
python3 infra/infra-ops/doctor.py --no-alert | tail -5
```

### 怎么算成功

- [ ] §1 准入验证 `rc=0`,keys 非空
- [ ] §2 全部 rc=0(`snapshot --selftest` = **28 过 0 败**)
- [ ] §3 `health.json` 含 `freshness_hours`;`usage-sweep-state.json` 已生成;
      crontab 只有 `0 * * * *` 与 `0 10 * * *`,**路径是 `infra/infra-ops/`**,**无 `*/15`**
- [ ] §4 `project-learner` 的 `mcp_servers` = **0**,`team-builder` ≥ **1**;`.gen` 无 `gate-discipline`
- [ ] §5 四个容器 Up;orchestrator infra **RW=true**、thin-brain **RW=false**
- [ ] §6 容器内五项 + `run-selftests.sh` 全绿;tick `count>=1`;`index.jsonl` 只含 allowlist 字段
- [ ] §7 `FastMCP 有 .resource: True`,`register 返回` 含 `{'templates': 5, ...}`,列出 **5 条** uriTemplate
- [ ] §8 ① keys 非空;② 各源 `ok=true`、**`health components` = 34**;
      ③ `X-OC-Cache` 恒 `miss`、耗时中位数 < 1s;④ PIDs 正常
- [ ] 拿真 token 实调一次 `https://mcp.enjoyapier.cloud/mcp`,不是 401

> **`health components` 是 34。** 旧单写 38、上一张合并单写 37,**都过时了** ——
> 别照那两个数字判失败。

### 怎么算失败(以及请额外贴什么)

| 现象 | 多半是 | 请额外贴 |
|---|---|---|
| `GET /admission` 返回 `{"keys":[]}` / 手拿 401 | §1 没做或做错 | `ls -la brain-mcp/gate/.state/` + §1 验证块完整输出。**别去查手的 token,方向错** |
| §7 报 `ResourceSurfaceUnavailable` 或 `.resource: False` | **本单预判的那个风险** | `pip show mcp` 完整输出。只需改一个文件,别用逃生阀绕过 |
| §7 报 `TypeError`/签名不符 | 同上 | 完整 traceback + `python3 -c "import inspect;from mcp.server.fastmcp import FastMCP;print(inspect.signature(FastMCP.resource))"` |
| 某源 `ok=false` | health/infra→§3①;usage→§3②;records→§6 | 该源 `error` 全文 |
| 快照耗时 > 1s | 首要嫌疑 memory/notebook(扫目录) | 5 次耗时。**不要用"加回缓存"掩盖** —— 那会推翻 freshness 重构的前提 |
| `.gen` diff 巨大 | 既有漂移,非本次引入 | 只贴 `git diff --stat team/.gen` |

---

## 已知风险 / 不可逆动作

1. 🔴 **§1 的手搬是唯一会"静默炸"的地方** —— 不报错,只是谁都进不来。
2. 🔴 **§0 的取证必须早于 §4 的 `install-team.sh`** —— 跑了就永久没证据。
3. ★ §5 重建容器会短暂中断面板 —— 需创始人点头。
4. **§5 给 orchestrator 扩了 `infra/` 写权限**(ro→rw)。这是权限扩大,是 infra-manager 那张单
   的既定设计(`infra-manager/manage` 是 founder 明确选择后的直接写,不生成草案、不二次确认;
   自动分诊永远不能选它)。未扩大 `brain-mcp/`/`team/`/`notebook/`。
5. `rm -rf dumper` 之前务必确认 §1 验证 `rc=0`。
6. **Tailscale ACL 至今没收窄** —— 现在能通是因为 tailnet 默认全通。独立安全待办,不在本单。
7. 日志/回报里 token、cookie、`.env` 全文**一律打码**;已泄漏的**先轮换再说**(README §5.3)。
8. 回滚:各批次可独立 revert —— `gate-removal`=`4d64897`、`mcp-servers-wipe`=`79ec84c`、
   `dumper 迁移`=`c820671`、`infra-manager`=`825cfd2`、`v1.2.0 的 Resources`=`dec4b50`。
   ⚠️ revert dumper 迁移后**准入清单要手动搬回 `dumper/.state/`**。

## 回报怎么写

在**本单**回一条 `002-core-report.md`(带 `status:`)。旧 9 张的关闭方式见
[`002-dev-brief.md`](002-dev-brief.md) —— 那张单列了逐张处置,照它走即可,
不必给每张都写一条回执。

必贴:§0 的 `/tmp/oc-mcpwipe-evidence.txt` 全文 · §1 的 keys 数 ·
§7 的完整输出 · §8② 的各源状态表 + ③ 的 5 次耗时 · 任何 `✗` 开头的自检行。
