"""brain-mcp - a scale gate for WorkItem storage at 500 records.

## What this gate protects against

Empirical measurement (before this rework): the file+YAML implementation
took 1.31s for `store.list()` at N=106, extrapolating to 6.2s at N=500 --
and an incident of exactly this shape already happened for real:
`workitem_dispatch.py:86` records that at 51 boards, recall_board went
from millisecond-scale to ~13 seconds, blowing straight through
preflight's 12s liveness-probe timeout. **That was a regression only a
full e2e test could catch**: in unit tests the store is a fake object
that returns two records, so listing it 51 times is still
millisecond-scale -- complexity problems don't show up on small
fixtures.

This file is the antidote to that "you can't rely on small fixtures"
lesson: every CI run generates 500 synthetic records, not to assert
"this should be fast" but to actually **measure** it and **cap** the
upper bound. Missing the cap is a hard failure, not a warning.

## Why the threshold is set here

Empirical measurement (real sqlite, not mocked): at N=500,
`store.list()` takes 29.70ms. CI runners are slower than a local
machine and may compete for CPU with other jobs, so the threshold
carries a 3x margin up to 150ms -- still more than 40x faster than the
pre-rework 6.2s baseline, not a margin loosened into meaninglessness.
"""
import copy
import os
import runpy
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
import oc_store as S  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402

N = 500
# 3x margin over the empirically measured 29.70ms, to leave enough room
# for CI runner jitter -- still more than 40x faster than the pre-rework
# 6.2s baseline, not a threshold loosened into meaninglessness.
LIST_BUDGET_MS = 150
GET_BY_ID_BUDGET_MS = 5

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def fixture():
    module = runpy.run_path(os.path.join(REPO, "project", "workitem",
                                        "workitem-ops", "validate_workitems.py"))
    return module["fixture"]()


root = tempfile.mkdtemp(prefix="oc-workitem-scale-")
try:
    os.environ["OC_DB_PATH"] = os.path.join(root, "oc.db")
    os.environ["OC_WORKITEM_ROOT"] = os.path.join(root, "projects")
    S.reset_init_cache()

    template = fixture()
    store = WorkItemStore(root=os.path.join(root, "projects"))

    t0 = time.perf_counter()
    for i in range(N):
        from project.workitem.model import workitem_context_config
        doc = copy.deepcopy(template)
        wid = "wi_scale%026d" % i
        doc["id"] = wid
        doc["status"] = "active" if i % 4 else "canceled"
        doc["context"] = workitem_context_config("work://one-creator/%s-scale" % wid)
        doc["runtime"] = {"board_ref": "kanban://one-creator/%s-scale" % wid,
                          "root_card_ref": None,
                          "binding_state": "pending", "last_error": None}
        store.create(doc)
    create_s = time.perf_counter() - t0
    print("创建 %d 件耗时: %.0f ms(不设闸,仅参考)" % (N, create_s * 1000))

    # -- Gate 1. store.list(): full scale, no mocks, measuring real sqlite --------
    t0 = time.perf_counter()
    result = store.list()
    list_ms = (time.perf_counter() - t0) * 1000
    check("① store.list() N=%d 件 < %d ms(实测基线 ≈30ms;改造前 6200ms)"
          % (N, LIST_BUDGET_MS), list_ms < LIST_BUDGET_MS, "%.1f ms" % list_ms)
    check("① 数量对得上(500 件、0 错)",
          len(result["items"]) == N and not result["errors"],
          (len(result["items"]), len(result["errors"])))

    # -- Gate 2. status-narrowed query: this is exactly the path live_boards() depends on --------
    t0 = time.perf_counter()
    active_only = store.list(status="active")
    active_ms = (time.perf_counter() - t0) * 1000
    expected_active = sum(1 for i in range(N) if i % 4)
    check("② store.list(status='active') 走索引,不必比全量列表慢",
          active_ms < LIST_BUDGET_MS, "%.1f ms" % active_ms)
    check("② status 收窄结果数量正确",
          len(active_only["items"]) == expected_active, len(active_only["items"]))

    # -- Gate 3. get_by_id(): used to scan every project directory, now an indexed point lookup --------
    sample_id = "wi_scale%026d" % (N // 2)
    t0 = time.perf_counter()
    for _ in range(50):
        store.get_by_id(sample_id)
    per_get_ms = (time.perf_counter() - t0) / 50 * 1000
    check("③ get_by_id() < %d ms/次(改造前需遍历全部项目目录)" % GET_BY_ID_BUDGET_MS,
          per_get_ms < GET_BY_ID_BUDGET_MS, "%.2f ms" % per_get_ms)

finally:
    shutil.rmtree(root, ignore_errors=True)
    S.reset_init_cache()

print("\nworkitem scale selftest: %d 过 · %d 败" % (sum(_ok), len(_ok) - sum(_ok)))
sys.exit(0 if all(_ok) else 1)
