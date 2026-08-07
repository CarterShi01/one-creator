"""brain-mcp · 四条结构不变量(docs/design/brain-mcp-architecture.md §8)。

★ 用 KNOWN_VIOLATIONS 让它先绿:这四条现在一定有违规(W5/W6 才修)。
  已知的列出来 = 债务可枚举;**新增的当场红**。
  修掉一条就从清单里删一条 —— 清单空了,这个闸就变成纯粹的防线。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def py_files(*parts):
    root = os.path.join(BRAIN, *parts)
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        out += [os.path.join(dirpath, f) for f in filenames if f.endswith(".py")]
    return out


def imported_names(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    return set(re.findall(r"^\s*(?:import|from)\s+([a-zA-Z_][\w.]*)", src, re.M))


def module_index(*parts):
    """目录下的模块名 → 它属于哪个子目录。"""
    out = {}
    root = os.path.join(BRAIN, *parts)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        owner = os.path.relpath(dirpath, root).split(os.sep)[0]
        for f in filenames:
            if f.endswith(".py"):
                out[f[:-3]] = owner
    return out


# ── 已知违规:每条写明它归哪个阶段修 ──────────────────────────────────────
KNOWN_VIOLATIONS = {
    # 不变量 1:kernel 反向依赖域。W6 用端口注入修。
    "kernel:scope->workitem_dispatch": "W6 端口注入(board_owner resolver)",
    "kernel:scope->viewer": "viewer 本身在 kernel,这条其实合法 —— 若报出来说明扫描逻辑要收窄",
    "kernel:surface->users_store": "W6 端口注入(cockpit_principals)",
    "kernel:home->users_store": "W6 端口注入(user home resolver)",
    # 不变量 2:域间互相 import。W5 抽用例时修。
    "domains:context->memory": "W5 抽 context read 用例/端口后消失",
    "domains:context->project": "W5 抽 context read 用例/端口后消失",
    "domains:context->work": "W5 抽 context read 用例/端口后消失",
    "domains:execution->memory": "W5 抽 work execution 用例后消失",
    "domains:execution->project": "W5 抽 work execution 用例后消失",
    "domains:execution->record": "W5 抽 work execution 用例后消失",
    "domains:execution->team": "W5 抽 work execution 用例后消失",
    "domains:execution->work": "W5 抽 work execution 用例后消失",
    "domains:identity->project": "W5 抽 onboard/session 用例后消失",
    "domains:work->execution": "W5 抽 open_work/accept_work 用例后消失",
    "domains:work->project": "W5 同上",
    "domains:work->agent": "W5 抽 work orchestration 用例后消失",
    "domains:work->memory": "W5 抽 work orchestration 用例后消失",
    "domains:work->record": "W5 抽 work orchestration 用例后消失",
    "domains:work->team": "W5 抽 work orchestration 用例后消失",
    "domains:memory->execution": "W5 抽 recall/deposit 用例后消失",
    "domains:memory->notebook": "W5 抽 recall/deposit 用例后消失",
    "domains:memory->project": "W5 抽 recall/deposit 用例后消失",
    "domains:memory->team": "W5 抽 deposit_learning 用例后消失",
    "domains:memory->work": "W5 抽 recall/deposit 用例后消失",
    "domains:project->execution": "W5 抽 project reachability 用例后消失",
    "domains:record->execution": "W5 抽 record projection 用例后消失",
    "domains:record->project": "W5 抽 record projection 用例后消失",
    "domains:schedule->execution": "W5 抽 schedule execution 用例后消失",
    "domains:schedule->identity": "W5 抽 schedule ownership 用例后消失",
    "domains:team->project": "W5 抽 team/project read 用例后消失",
    # 不变量 3:域缺少真相/外部适配痕迹。W5 放 view 后再收口。
    "domains:notebook->store_or_adapter": "W5 给 notebook 域补 view/store 边界后消失",
    # 不变量 4:用例文件逐个抽出。W5 每完成一个就删对应条目。
    "usecases:open_work": "W5 抽 open_work 用例后消失",
    "usecases:plan_work": "W5 抽 plan_work 用例后消失",
    "usecases:accept_work": "W5 抽 accept_work 用例后消失",
    "usecases:abandon_work": "W5 抽 abandon_work 用例后消失",
    "usecases:pull_next": "W5 抽 pull_next 用例后消失",
    "usecases:report_work": "W5 抽 report_work 用例后消失",
    "usecases:respond_pending": "W5 抽 respond_pending 用例后消失",
    "usecases:deposit_learning": "W5 抽 deposit_learning 用例后消失",
    "usecases:harvest_work": "W5 抽 harvest_work 用例后消失",
    "usecases:onboard_user": "W5 抽 onboard_user 用例后消失",
}

domain_of = module_index("domains")
domains = sorted(set(domain_of.values()))
check("扫到了域(domains/ 建起来了)", len(domains) >= 10, domains)

# ── 不变量 1:kernel 不 import domains / usecases ────────────────────────
kernel_mods = set(module_index("kernel"))
violations_1 = []
for path in py_files("kernel"):
    for name in imported_names(path):
        head = name.split(".")[0]
        if head in domain_of and head not in kernel_mods:
            key = "kernel:%s->%s" % (os.path.basename(path)[:-3], head)
            if key not in KNOWN_VIOLATIONS:
                violations_1.append(key)
check("★ 不变量 1:kernel 不反向依赖 domains(新增的当场红)", not violations_1, violations_1)

# ── 不变量 2:domains/A 不 import domains/B ──────────────────────────────
violations_2 = []
for path in py_files("domains"):
    mine = os.path.relpath(path, os.path.join(BRAIN, "domains")).split(os.sep)[0]
    for name in imported_names(path):
        head = name.split(".")[0]
        other = domain_of.get(head)
        if other and other != mine:
            key = "domains:%s->%s" % (mine, other)
            if key not in KNOWN_VIOLATIONS:
                violations_2.append(key)
check("★ 不变量 2:域之间不互相 import(跨域只经 ref)",
      not sorted(set(violations_2)), sorted(set(violations_2)))

# ── 不变量 3:每个域要么有 _store 要么有 _adapter ────────────────────────
# ⚠️ 存量文件不改名(见设计章 §3 命名纪律),所以这条按**语义**判:
#    域内是否出现「持久化写」或「外部 authority 调用」的痕迹。
STORE_HINT = re.compile(r"oc_store|connect_closing|INSERT INTO|atomic_file|memory_space")
ADAPTER_HINT = re.compile(r"hermes_native|hermes_cli|subprocess\.run|_repo\.\w+_api|requests\.|httpx")
EMPTY_OK = {"goal", "infra", "usage"}          # W5 才往里放 view
missing = []
for d in domains:
    if d in EMPTY_OK:
        continue
    blob = "".join(open(p, encoding="utf-8", errors="replace").read()
                   for p in py_files("domains", d))
    key = "domains:%s->store_or_adapter" % d
    if not (STORE_HINT.search(blob) or ADAPTER_HINT.search(blob)) and key not in KNOWN_VIOLATIONS:
        missing.append(d)
check("★ 不变量 3:每个域要么持真相要么适配外部(两者皆无 = 它不是域)",
      not missing, missing)

# ── 不变量 4:碰 ≥2 个域的写动作要有用例文件 ────────────────────────────
usecase_dir = os.path.join(BRAIN, "usecases")
if os.path.isdir(usecase_dir):
    have = {f[:-3] for f in os.listdir(usecase_dir) if f.endswith(".py")}
    expected = {"open_work", "plan_work", "accept_work", "abandon_work", "pull_next",
                "report_work", "respond_pending", "deposit_learning", "harvest_work",
                "declare", "onboard_user"}
    missing_usecases = sorted(
        name for name in expected - have if "usecases:%s" % name not in KNOWN_VIOLATIONS)
    check("★ 不变量 4:11 个用例都有文件", not missing_usecases, missing_usecases)
else:
    print("SKIP 不变量 4:usecases/ 尚未建立(W5)")

# ── 债务可见 ────────────────────────────────────────────────────────────
print("\n已知违规(%d 条,各归其阶段修):" % len(KNOWN_VIOLATIONS))
for key, why in sorted(KNOWN_VIOLATIONS.items()):
    print("  · %s —— %s" % (key, why))

print(f"\narchitecture selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
