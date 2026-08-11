"""brain-mcp · WorkItem 存储的 500 件规模性能闸(ADR 0097 W7)。

## 这条闸防的是什么

摸排实测(改造前):文件+YAML 实现在 N=106 时 `store.list()` 要 1.31 s,
外推 N=500 要 6.2 s——而同形状的事故已经真实发生过一次:
`workitem_dispatch.py:86` 记着「51 块板 → recall_board 从毫秒级涨到 ~13 秒,
直接超过 preflight 的 12s 探活超时……**这是一次全量 e2e 才抓得到的回归**:
单测里 store 是个返回两条记录的假对象,列 51 次也是毫秒级——复杂度问题在
小夹具上不显形。」

本文件就是那个"不能只用小夹具"的教训的解药:每次 CI 都跑 500 件合成数据,
不是断言"应该很快",是**量**出来、**卡**上限。上限不达标 = 硬红,不是警告。

## 为什么阈值定在这里

ADR 0097 W2 实测(真实 sqlite,非 mock):N=500 时 `store.list()` 29.70 ms。
CI runner 比本机慢、且可能与其他 job 抢 CPU,阈值放 3 倍余量到 150 ms ——
仍然比改造前的 6.2 s 快 40 倍以上,不是"放到失去意义"的宽松。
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
# 3x 摸排实测(29.70ms)的余量,给 CI runner 的抖动留够空间,
# 仍然比改造前 6.2s 的基线快 40 倍以上 —— 不是放水到失去意义的阈值。
LIST_BUDGET_MS = 150
GET_BY_ID_BUDGET_MS = 5

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def fixture():
    module = runpy.run_path(os.path.join(REPO, "workitem", "workitem-ops", "validate_workitems.py"))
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
        doc = copy.deepcopy(template)
        wid = "wi_scale%026d" % i
        doc["id"] = wid
        doc["status"] = "active" if i % 4 else "canceled"
        doc["context"]["root_ref"] = "repo://one-creator/docs/work/%s-scale" % wid
        doc["runtime"] = {"board_ref": "kanban://one-creator/%s-scale" % wid,
                          "root_card_ref": None,
                          "binding_state": "pending", "last_error": None}
        store.create(doc)
    create_s = time.perf_counter() - t0
    print("创建 %d 件耗时: %.0f ms(不设闸,仅参考)" % (N, create_s * 1000))

    # ── 闸 ① store.list():全量,无 mock,量的是真实 sqlite ──────────────────
    t0 = time.perf_counter()
    result = store.list()
    list_ms = (time.perf_counter() - t0) * 1000
    check("① store.list() N=%d 件 < %d ms(实测基线 ≈30ms;改造前 6200ms)"
          % (N, LIST_BUDGET_MS), list_ms < LIST_BUDGET_MS, "%.1f ms" % list_ms)
    check("① 数量对得上(500 件、0 错)",
          len(result["items"]) == N and not result["errors"],
          (len(result["items"]), len(result["errors"])))

    # ── 闸 ② status 收窄查询:live_boards() 依赖的正是这条路径 ──────────────
    t0 = time.perf_counter()
    active_only = store.list(status="active")
    active_ms = (time.perf_counter() - t0) * 1000
    expected_active = sum(1 for i in range(N) if i % 4)
    check("② store.list(status='active') 走索引,不必比全量列表慢",
          active_ms < LIST_BUDGET_MS, "%.1f ms" % active_ms)
    check("② status 收窄结果数量正确",
          len(active_only["items"]) == expected_active, len(active_only["items"]))

    # ── 闸 ③ get_by_id():曾经要遍历所有项目目录,现在是索引点查 ────────────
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
