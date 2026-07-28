---
ticket: 2026-07-28-cockpit-run-records
seq: 001
side: dev
---

# Cockpit Run 终态回执 + 全板同步 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 基于哪个 commit

```text
one-creator@4e026c6    task_runs 终态→Records + 跨容器文件锁 + 全板 housekeeping + cron doctor
oc-cockpit@f856559     Run 详情 + completed Run→project memory 候选 + records:// 来源回链
```

## 这次部署改变什么

- Hermes 原生 `task_runs` 是唯一终态源:`completed→completed`,`reclaimed→canceled`,执行故障→`failed`。
- `blocked` 不写终态回执;open/未知 outcome 不猜。
- 每 5 分钟 no-agent cron 遍历全部已知 board,把终态 attempt 幂等写进
  `hermes-home/memories/records/index.jsonl`。
- Cockpit 与 cron 是两个进程;两边写同一 JSONL 时用共享 inode 的 POSIX advisory lock。
- 第一次手工跑会回填每板最近最多 2000 条 closed runs。这是预期,只写 metadata,不写 summary/result/error。

## 请 core 执行

```bash
set -euo pipefail
cd /path/to/one-creator
git pull --ff-only
test "$(git rev-parse --short HEAD)" = "4e026c6"

# 长驻 Python 进程要重新 import Records/egress 新代码。
docker compose up -d --force-recreate hermes-agent brain-mcp brain-mcp-orchestrator

# 真实 Hermes vendor 环境下跑相关门。
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_run_outcomes.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_housekeeping_records.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_records.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/tests/selftest_runs_projection.py
docker exec oc-hermes-agent python3 /one-creator/brain-mcp/projection/snapshot.py --selftest

# 查重后只注册一次。jobs.json 是运行态权威,随 hermes-home 自己的 git 备份。
if ! grep -q 'housekeeping_tick.py' hermes-home/cron/jobs.json; then
  docker exec oc-hermes-agent hermes cron create \
    --schedule '*/5 * * * *' --no-agent \
    --script 'python3 /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py'
fi

# 立即手跑一次全板同步,同时验返回形状。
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

# 索引必须每行都是 metadata-only JSON,并可见三态中的实际存量(不要求三态都已有真实样本)。
python3 - <<'PY'
import json, pathlib
p=pathlib.Path('hermes-home/memories/records/index.jsonl')
rows=[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
allowed={'schema_version','receipt_id','type','timestamp','actor','target_refs','outcome','evidence_refs','memory_ref'}
assert rows and all(set(r) <= allowed for r in rows), (len(rows), rows[-1] if rows else None)
assert all(not ({'summary','result','error','metadata','body'} & set(r)) for r in rows)
print({'count': len(rows), 'run_outcomes': sorted({r['outcome'] for r in rows if r['type']=='run'})})
PY

# job 真存在 + doctor 能看见。
grep -n 'housekeeping_tick.py' hermes-home/cron/jobs.json
python3 infra/ops/doctor.py --no-alert | grep -E 'hermes-cron-run-records|doctor:'

# 人面快照最终能读到 Records 源。
curl -fsS http://127.0.0.1:8932/cockpit/snapshot \
  | python3 -c 'import json,sys;d=json.load(sys.stdin);print({"source":d["sources"].get("records"),"count":len(d.get("records",[]))});assert d["sources"]["records"]["ok"]'
```

## 怎么算成功

- 4 个 focused selftest + snapshot selftest 全绿。
- 手工 tick 返回 `count>=1`,每板 `records.ok=true`。
- `index.jsonl` 每行只含 allowlist 字段,无 summary/result/error/metadata/body。
- `jobs.json` 恰好能 grep 到 `housekeeping_tick.py`;doctor 该组件不是 red。
- `/cockpit/snapshot` 的 `sources.records.ok=true`。

## 怎么算失败(以及请回报什么)

写 `002-core-report.md`,状态用 `needs-dev`,只贴:

1. 失败命令、退出码、前后各约 20 行。
2. `docker compose ps hermes-agent brain-mcp brain-mcp-orchestrator`。
3. `/tmp/cockpit-run-records-sync.json`(它只有计数/ID,仍检查后再贴;不要贴 index.jsonl 全文)。
4. `grep -n 'housekeeping_tick.py' hermes-home/cron/jobs.json` 输出。

## 已知风险 / 不可逆动作

- 首次同步会回填历史 closed runs;按稳定 `run:<board>:<run_id>` 幂等,重复跑不重复写。
- 不要删除或手改 `index.jsonl`;损坏行会让整源 fail-closed,不会静默跳过证据。
- 不要把 `hermes-home/cron/jobs.json` 提交进 one-creator;它属于 hermes-home 独立 git。
- 日志、报告与 git 一律不要贴 token/cookie/.env。