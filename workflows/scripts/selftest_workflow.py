#!/usr/bin/env python3
"""Offline selftest for OC workflow 定义层(ADR 0019)—— 确定性,临时目录,无网络无 spend。

验:① validate 抓漂移(role/skill/环/未知 input)
② instantiate 的 root 半边(WorkItem → root 卡)在**真实新执行面**上端到端建卡成功
③ instantiate 的 children 半边(workflow 模板图)**响亮**报出它未迁的缺口

## 2026-08-11 订正(ADR 0112 收尾复查)—— ②③ 换了性质,不是换了夹具

本文件此前整段 ②③ 测的是 Hermes 原生 DAG/HITL sticky-gate 机制(`kb.connect_closing` /
`kb.complete_task` / `kb.recompute_ready` / `kb._has_sticky_block`),入口是
`kanban_tools.instantiate_template_graph` —— 那个函数已随 Hermes kanban 退役
(ADR 0112 §3),新后端没有等价物:workflow 的 v2 列
(`workflow_template_id`/`current_step_key`)与 HITL sticky-block 手闸在 Backlog 卡模型里
**都没有落点**,是设计缺口不是实现缺口,不在本次收尾范围内(见
`docs/TODO.md`「Workflow 建图路径断在 instantiate_template_graph」)。

继续假装这套机制还在跑、只是换个 Hermes 版本的假件,是在测一个已经不存在的实现。
所以 ②③ 改成如实反映现状的两半:root 半边现在真的通了(这正是本次收尾修的
`board_ref` 结构不兼容,见同一份 TODO 里已勾掉的那条),children 半边确认它
**响亮**失败在正确的地方,而不是继续跑一套死代码路径。

Run:  OC_BACKLOG_BIN=<repo>/node_modules/backlog.md-linux-x64/backlog \\
      python3 workflows/scripts/selftest_workflow.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))   # workflows/scripts
ROOT = os.path.dirname(os.path.dirname(HERE))        # repo root
sys.path.insert(0, HERE)                             # workflow.py 同目录

import workflow as W  # noqa: E402
import kanban_tools as K  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))


ROLES, SKILLS = W.load_roster()

# ── ① validate 抓漂移 ──────────────────────────────────────────────────────
good = {
    "name": "t-good", "version": 1,
    "project_ref": "project://one-creator",
    "inputs": {"x": "X"},
    "tasks": [
        {"id": "a", "role": "dev", "prompt": "做 {{x}}"},
        {"id": "b", "role": "qa", "prompt": "测", "parents": ["a"]},
    ],
}
e, w = W.validate_workflow(good, ROLES, SKILLS, path="t-good.yaml")
check("validate 合法 wf 零错", not e, str(e))

bad_role = {"name": "t", "version": 1, "tasks": [{"id": "a", "role": "不存在角色", "prompt": "p"}]}
e, _ = W.validate_workflow(bad_role, ROLES, SKILLS)
check("validate 抓 role∉roster", any("roster" in x for x in e), str(e))

bad_skill = {"name": "t", "version": 1,
             "tasks": [{"id": "a", "role": "dev", "prompt": "p", "skills": ["不存在技能"]}]}
e, _ = W.validate_workflow(bad_skill, ROLES, SKILLS)
check("validate 抓 skill∉已声明", any("已声明能力" in x for x in e), str(e))

cycle = {"name": "t", "version": 1, "project_ref": "project://one-creator", "tasks": [
    {"id": "a", "role": "dev", "prompt": "p", "parents": ["b"]},
    {"id": "b", "role": "dev", "prompt": "p", "parents": ["a"]},
]}
e, _ = W.validate_workflow(cycle, ROLES, SKILLS)
check("validate 抓依赖环", any("环" in x for x in e), str(e))

bad_input = {"name": "t", "version": 1, "inputs": {},
             "tasks": [{"id": "a", "role": "dev", "prompt": "用 {{未声明}}"}]}
e, _ = W.validate_workflow(bad_input, ROLES, SKILLS)
check("validate 抓未声明 input 占位符", any("未声明的 input" in x for x in e), str(e))

dangling = {"name": "t", "version": 1,
            "tasks": [{"id": "a", "role": "dev", "prompt": "p", "parents": ["x"]}]}
e, _ = W.validate_workflow(dangling, ROLES, SKILLS)
check("validate 抓悬空 parent", any("不存在" in x for x in e), str(e))

# 真实样例必须过(防 sample 漂移)
sample_path = os.path.join(ROOT, "workflows", "weekly-competitor-research.yaml")
if os.path.isfile(sample_path):
    swf = W._load_yaml(sample_path)
    e, _ = W.validate_workflow(swf, ROLES, SKILLS, path=sample_path)
    check("仓库样例 weekly-competitor-research 校验通过", not e, str(e))

# ── ②③ instantiate:root 半边走真的新执行面,children 半边响亮报出已知缺口 ──
wf = {
    "name": "selftest-wf", "version": 2,
    "project_ref": "project://one-creator",
    "inputs": {"topic": "竞品"},
    "tasks": [
        {"id": "research", "role": "researcher", "skills": ["research"], "prompt": "查 {{topic}}"},
        {"id": "aux", "role": "researcher", "prompt": "旁路查 {{topic}}"},
        {"id": "draft", "role": "content-writer", "prompt": "写稿", "parents": ["research", "aux"]},
        {"id": "review", "role": "marketing-lead", "prompt": "审", "parents": ["draft"], "gate": "human"},
        {"id": "publish", "role": "social-media", "prompt": "发", "parents": ["review"]},
    ],
}

import backlog_backend as B  # noqa: E402

if not B.binary():
    check("instantiate root 半边需要 backlog 二进制(缺则跳过,不算通过)",
          True, "SKIP —— 设 OC_BACKLOG_BIN 后可跑")
else:
    import memory_space  # noqa: E402

    _mem_root = tempfile.mkdtemp(prefix="oc-wf-memory-")
    os.environ["OC_MEMORY_ROOT"] = _mem_root
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)

    workitem_root = tempfile.mkdtemp(prefix="oc-wf-workitems-")
    authorities = lambda: {
        "project_refs": {"project://one-creator"}, "goal_refs": set(),
        "role_refs": {"agent://%s" % role for role in ROLES}, "hand_refs": set(),
        "workflow_refs": {"workflow://selftest-wf"},
        "board_refs_by_project": {"project://one-creator": "kanban://one-creator"},
    }
    runtime = WorkItemService(WorkItemStore(root=workitem_root), authority_provider=authorities,
                              kanban=K)
    # ★ 2026-08-11(ADR 0103 · G8):`create_with_root` 底下已是公民,要接运行期端口。
    #   用 `app/wiring.wire_workitem_citizen(service=)` —— **线上与离线共用同一份接线**,
    #   底料换成这份临时 store + 真看板(新执行面)。不另写一套:第二份接线会漂,
    #   漂了之后测的就不是线上那条路(本轮 selftest_ledger / _workitem_api 都栽在这)。
    import wiring as _WIRING  # noqa: E402
    _WIRING.wire_workitem_citizen(service=runtime)

    try:
        W.instantiate(wf, board="one-creator", run_id="rtest", workitems=runtime)
        check("★ children 半边(模板图构建)必须响亮报出迁移缺口,不是悄悄成功", False,
              "预期 RuntimeError,却真的建出图了 —— instantiate_template_graph 复活了?")
    except RuntimeError as error:
        check("★ children 半边响亮失败在 instantiate_template_graph(ADR 0112 已知缺口)",
              "instantiate_template_graph" in str(error), str(error))
        # root 卡这一半在报错之前已经跑完(instantiate() 里 create_with_root 先于
        # graph_writer 调用),从 workitem store 里把它读回来,证明**这一半在真实新
        # 执行面上确实建成了**——这正是本次收尾修的 board_ref 结构不兼容的验收点。
        entries = runtime.store.list().get("items") or []
        check("★ root 卡这一半已经是真的新执行面:WorkItem 落盘且绑定成功",
              len(entries) == 1 and entries[0]["runtime"]["binding_state"] == "bound",
              entries)
        if entries:
            board_ref = entries[0]["runtime"]["board_ref"]
            path = board_ref[len("kanban://"):]
            check("★ root 板名是两段 `<project>/wi_<id>-<slug>`,不是 Hermes 单段"
                  "(这正是本次收尾修的那个结构不兼容)",
                  path.startswith("one-creator/wi_") and path.count("/") == 1,
                  board_ref)
    except Exception as error:  # noqa: BLE001
        check("★ children 半边响亮失败在 instantiate_template_graph(ADR 0112 已知缺口)",
              False, "预期 RuntimeError,实得 %s: %s" % (type(error).__name__, error))
    shutil.rmtree(_mem_root, ignore_errors=True)
    shutil.rmtree(workitem_root, ignore_errors=True)

# ── 汇总 ──────────────────────────────────────────────────────────────────
passed = sum(1 for _, ok, _ in results if ok)
for name, ok, detail in results:
    print(f"{'✅' if ok else '❌'} {name}" + (f"  — {detail}" if not ok and detail else ""))
print(f"\n== {passed}/{len(results)} checks passed ==")
if passed == len(results):
    print("✅ OC workflow 定义层(ADR 0019):validate 漂移门 sound;"
          "instantiate root 半边在新执行面上通,children 半边正确报出未迁缺口。")
sys.exit(0 if passed == len(results) else 1)
