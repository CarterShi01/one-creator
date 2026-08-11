#!/usr/bin/env python3
"""selftest_hermes_contract — ADR 0033 兜底契约门(keystone)。

OC 深耦合自有 fork 脑的进程内 `kanban_db` 事务面(经反腐层 hermes_native),且 Hermes 无 semver/
稳定性契约。本测把那层耦合**焊牢**:bump pin / 升级 Hermes 时漂移即【硬红】(exit 1),不再静默到运行时。

两档(同 selftest_layering):
  · 静态(vendor-free,裸 CI 也跑):反腐层是唯一 import 站点 + 去脆耦合不变量(无私有 decompose、无 run_agent)。
  · 运行(vendor 在场才跑):~25 个 kanban_db 函数【存在 + 关键参数名匹配】(签名漂移即红)+ claim→run-id 守卫→
    complete 事务冒烟 + patch 符号在 + `hermes chat` CLI 契约(-q/-Q flag,给 ADR 0033 步② 新公开依赖兜底)。

Run:  python3 brain-mcp/selftest_hermes_contract.py
"""
import inspect
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)   # restructure: selftests 住 brain-mcp/tests/ → 源码/引导在 brain-mcp/
REPO = os.path.dirname(BRAIN)   # → repo 根(brain-mcp 上一级)
sys.path.insert(0, BRAIN); import _paths  # noqa: F401,E402  (restructure: brain-mcp 全子目录入 sys.path)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


# ── 契约清单(OC 实际依赖的 kanban_db 面;改 = 故意,改这里 + 同步代码)──────────────
CONTRACT_SYMBOLS = [
    "add_comment", "archive_task", "block_task", "board_exists", "build_worker_context",
    "claim_task", "complete_task", "connect_closing", "create_task", "decompose_triage_task",
    "get_current_board", "get_task", "heartbeat_worker", "kanban_db_path", "list_attachments",
    "list_boards", "list_comments", "list_events", "list_tasks", "parent_results",
    "recompute_ready", "release_stale_claims", "unblock_task", "write_txn", "_append_event",
]
# 关键参数名(OC 按名传;rename 即破契约 → 红)
CONTRACT_PARAMS = {
    "create_task": ["title", "body", "assignee", "created_by", "idempotency_key",
                    "parents", "board", "initial_status", "triage"],
    "decompose_triage_task": ["task_id", "root_assignee", "children", "author", "auto_promote"],
    "claim_task": ["claimer"],
    "complete_task": ["result", "expected_run_id"],
    "block_task": ["reason", "expected_run_id"],
    "list_tasks": ["status", "assignee", "limit"],
    "get_task": ["task_id"],
}
PATCH_SYMBOLS = ["_default_spawn", "_handoff_worker_argv"]  # ADR 0033 步④:infra/build/patches/0001

# cron 面(座舱定时任务读写 + 只读投影共用同一个上游模块)。同 kanban_db:上游 rename 即红,
# 不再等到创始人在座舱点「暂停」时才发现 `pause_job` 没了。
CRON_SYMBOLS = ["list_jobs", "get_job", "create_job", "update_job", "remove_job",
                "pause_job", "resume_job", "mark_job_run", "save_job_output", "OUTPUT_DIR"]
CRON_PARAMS = {
    "create_job": ["prompt", "schedule", "name", "deliver", "skills", "model", "provider"],
    "pause_job": ["reason"],
}
CRON_SCHED_SYMBOLS = ["run_job"]   # 刻意只依赖这一个公开符号(私有投递面不耦合)

# ── 静态档:反腐层单一站点 + 去脆耦合不变量 ────────────────────────────────────────
# production 模块(排除 selftest_* 与反腐层自身);+ 被 ADR 0033 降耦的 team 侧文件。
# restructure: production .py 已分语义子目录,递归收集(排除 selftest_*、反腐层自身、引导、tests/)
_PROD = []
for _root, _dirs, _files in os.walk(BRAIN):
    if "tests" in _root.split(os.sep):
        continue
    for _f in _files:
        if _f.endswith(".py") and not _f.startswith("selftest") and _f not in ("hermes_native.py", "_paths.py"):
            _PROD.append(os.path.join(_root, _f))
_PROD += [os.path.join(REPO, "team", "team-ops", "routing", "score_native.py"),
          os.path.join(REPO, "workflows", "scripts", "workflow.py")]
# 注:oc-reflux-reflect.py 现在 brain-mcp/ 内,已由上面 listdir(HERE) 自动纳入。


def _src(p):
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


_kb_offenders = [os.path.basename(p) for p in _PROD
                 if re.search(r"from\s+hermes_cli\s+import\s+kanban_db|import\s+hermes_cli\.kanban_db", _src(p))]
check("反腐层是 kanban_db 唯一 import 站点(production 全经 hermes_native)",
      not _kb_offenders, ("直 import 的:" + ", ".join(_kb_offenders)) if _kb_offenders else "仅 hermes_native")

_dec = [os.path.basename(p) for p in _PROD
        if "from hermes_cli.kanban_decompose import" in _src(p)]
check("无 kanban_decompose 私有 import(步① 已删复刻面)",
      not _dec, ("残留:" + ", ".join(_dec)) if _dec else "零私有 decompose 耦合")

_ra = [os.path.basename(p) for p in _PROD
       if re.search(r"from\s+run_agent\s+import|^\s*import\s+run_agent", _src(p), re.M)]
check("无 run_agent/AIAgent import(步② 已转公开 CLI)",
      not _ra, ("残留:" + ", ".join(_ra)) if _ra else "零 run_agent 耦合")

# hermes_native 自身必须有且仅有那一处 import(按行首锚定,排除 docstring 里的散文提及)
_hn_path = next((os.path.join(r, "hermes_native.py") for r, _d, fs in os.walk(BRAIN)
                 if "hermes_native.py" in fs), os.path.join(HERE, "hermes_native.py"))
_hn = _src(_hn_path)
_hn_imports = sum(1 for ln in _hn.splitlines() if ln.strip().startswith("from hermes_cli import kanban_db"))
check("hermes_native.py 持有唯一的 from hermes_cli import kanban_db(其余全经它)",
      _hn_imports == 1, f"实际 import 行数={_hn_imports}")

# ── cron 单一 import 站点 ──────────────────────────────────────────────────────
# 此前**没有**这条:cron 只有只读投影时,唯一的调用点就在 adapter 里,靠"只有一处"隐式成立。
# 现在座舱有了读写面(native/cron/ + intent/cockpit/cron_api.py),调用点变多 ——
# 靠遗忘来守单门不行了,和 gate/surface.py 里那条 claim/sweep 的教训一模一样。
_cron_offenders = [os.path.basename(p) for p in _PROD
                   if re.search(r"^\s*(from\s+cron\s+import|import\s+cron\.(jobs|scheduler))",
                                _src(p), re.M)]
check("反腐层是 cron.jobs/scheduler 唯一 import 站点(production 全经 hermes_native)",
      not _cron_offenders,
      ("直 import 的:" + ", ".join(_cron_offenders)) if _cron_offenders else "仅 hermes_native")

_hn_cron = sum(1 for ln in _hn.splitlines()
               if ln.strip().startswith(("from cron import jobs", "from cron import scheduler")))
check("hermes_native.py 持有唯一的 cron.jobs + cron.scheduler import(恰好 2 行)",
      _hn_cron == 2, f"实际 import 行数={_hn_cron}")

# P6 binding saga: OC adapter may only reach Hermes through kanban_tools, whose
# marker create/lookup surface is statically present even on vendor-free CI.
_kt_path = next((os.path.join(r, "kanban_tools.py") for r, _d, fs in os.walk(BRAIN)
             if "kanban_tools.py" in fs), "")
_kt = _src(_kt_path)
check("P6 marker create 经原生 created_by+idempotency_key",
    "created_by=created_by" in _kt and "idempotency_key=idempotency_key" in _kt)
check("P6 recovery lookup find_by_created_by 在唯一 Kanban 反腐面",
    re.search(r"^def\s+find_by_created_by\b", _kt, re.M) is not None)

# ── 运行档:vendor 在场才跑(签名契约 + 事务冒烟 + CLI 契约)──────────────────────
try:
    sys.path.insert(0, HERE)
    import hermes_native
    kb = hermes_native.kb()
except Exception as e:  # noqa: BLE001 — 裸 host 无 hermes → 静态档已守,运行档跳过
    print(f"⏭️  运行档跳过(hermes_cli 不可 import:{e})——静态档已守不变量")
    kb = None

if kb is not None:
    missing = [s for s in CONTRACT_SYMBOLS + PATCH_SYMBOLS if not hasattr(kb, s)]
    check(f"kanban_db 契约 {len(CONTRACT_SYMBOLS)} 函数 + {len(PATCH_SYMBOLS)} patch 符号全在",
          not missing, ("缺:" + ", ".join(missing)) if missing else "全在")

    drift = []
    for fn, params in CONTRACT_PARAMS.items():
        if not hasattr(kb, fn):
            drift.append(f"{fn}(缺)")
            continue
        have = set(inspect.signature(getattr(kb, fn)).parameters)
        miss = [p for p in params if p not in have]
        if miss:
            drift.append(f"{fn} 缺参 {miss}")
    check("关键函数参数名匹配契约(rename 即漂移→红)",
          not drift, ("漂移:" + " · ".join(drift)) if drift else "签名稳")

    # 事务冒烟:create→claim(run_id)→check_run(alive)→[stale run 守卫]→complete(done)
    try:
        import kanban_tools as K
        b = "hermes-contract-smoke"
        cid = K.create("ADR0033 契约冒烟(临时)", assignee="dev", board=b)["id"]
        run_id = K.claim(cid, board=b, claimer="contract").get("run_id")
        alive = K.check_run(cid, run_id, board=b).get("alive")
        # run-id 守卫:用错的 expected_run_id complete → 必须被拒(卡仍 running)
        bad = K.complete(cid, result="x", expected_run_id=(run_id or 0) + 999, board=b)
        guarded = (K.get(cid, board=b).get("status") == "running")
        ok = K.complete(cid, result="contract ok", expected_run_id=run_id, board=b).get("ok")
        done = (K.get(cid, board=b).get("status") == "done")
        K.archive_task(cid, board=b) if hasattr(K, "archive_task") else None
        check("事务冒烟:claim→run-id 守卫→complete 全对",
              bool(run_id) and alive and guarded and ok and done,
              f"run_id={run_id} alive={alive} guarded={guarded} ok={ok} done={done}")
    except Exception as e:  # noqa: BLE001
        check("事务冒烟:claim→run-id 守卫→complete 全对", False, f"异常:{e}")

    # cron 契约:符号 + 关键参数名。**不做写冒烟** —— 建一个真 job 会被调度器捡走真的去跑,
    # 那是自测里唯一一件会花钱、且会在创始人的投递渠道里冒出来的事。读契约足够挡住 rename。
    try:
        cj = hermes_native.cron_jobs()
        cron_missing = [s for s in CRON_SYMBOLS if not hasattr(cj, s)]
        check(f"cron.jobs 契约 {len(CRON_SYMBOLS)} 符号全在",
              not cron_missing, ("缺:" + ", ".join(cron_missing)) if cron_missing else "全在")
        cron_drift = []
        for fn, params in CRON_PARAMS.items():
            if not hasattr(cj, fn):
                cron_drift.append(f"{fn}(缺)")
                continue
            have = set(inspect.signature(getattr(cj, fn)).parameters)
            miss = [p for p in params if p not in have]
            if miss:
                cron_drift.append(f"{fn} 缺参 {miss}")
        check("cron.jobs 关键参数名匹配契约", not cron_drift,
              ("漂移:" + " · ".join(cron_drift)) if cron_drift else "签名稳")
        cs = hermes_native.cron_scheduler()
        sched_missing = [s for s in CRON_SCHED_SYMBOLS if not hasattr(cs, s)]
        check("cron.scheduler 契约(只依赖公开的 run_job)",
              not sched_missing, ("缺:" + ", ".join(sched_missing)) if sched_missing else "全在")
    except Exception as e:  # noqa: BLE001
        check("cron.jobs / cron.scheduler 契约", False, f"异常:{e}")

# ── CLI 契约(hermes chat 在 PATH 才跑):给 ADR 0033 步② 新公开依赖兜底 ─────────────
_hermes = shutil.which("hermes") is not None
if _hermes:
    h = subprocess.run(["hermes", "chat", "--help"], capture_output=True, text=True)
    flags_ok = h.returncode == 0 and "-q" in h.stdout and ("-Q" in h.stdout or "--quiet" in h.stdout)
    check("hermes chat CLI 契约(-q/-Q flag 在;步②/议事依赖)", flags_ok,
          "" if flags_ok else f"rc={h.returncode} stdout尾={h.stdout[-120:]}")
else:
    print("⏭️  hermes CLI 不在 PATH → 跳过 CLI 契约(裸 host;容器内必跑)")

_ok, _n = sum(results), len(results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ Hermes 耦合契约:反腐层单门 + 去脆耦合 + kanban_db 签名/事务 + CLI flag —— 焊牢,bump pin 漂移即红。")
