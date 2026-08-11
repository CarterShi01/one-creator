"""brain-mcp · 四条结构不变量(docs/design/brain-mcp-architecture.md §8)。

KNOWN_VIOLATIONS 必须保持为空:四条结构不变量已经是防线,不是债务账本。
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


def module_paths(*parts):
    """目录下的模块名 → 相对 brain-mcp 的路径列表。"""
    out = {}
    root = os.path.join(BRAIN, *parts)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for f in filenames:
            if f.endswith(".py"):
                out.setdefault(f[:-3], []).append(os.path.relpath(os.path.join(dirpath, f), BRAIN))
    return out


def layer_of_path(path):
    parts = path.split(os.sep)
    if parts[0] == "domains":
        return "domains/%s" % parts[1]
    return parts[0]


# ── 已知违规:每条写明它归哪个阶段修 ──────────────────────────────────────
KNOWN_VIOLATIONS = {}

domain_of = module_index("domains")
domains = sorted(set(domain_of.values()))
check("扫到了域(domains/ 建起来了)", len(domains) >= 10, domains)
all_modules = {}
for top in ("domains", "app", "kernel", "usecases", "offline"):
    if os.path.isdir(os.path.join(BRAIN, top)):
        for name, paths in module_paths(top).items():
            all_modules.setdefault(name, []).extend(paths)
module_layers = {name: sorted({layer_of_path(path) for path in paths})
                 for name, paths in all_modules.items()}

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

# ── 不变量 2b:domains 不反向依赖 app/usecases ──────────────────────────
violations_2b = []
for path in py_files("domains"):
    mine = os.path.relpath(path, BRAIN)
    for name in imported_names(path):
        layers = module_layers.get(name.split(".")[0]) or []
        if "app" in layers or "usecases" in layers:
            violations_2b.append("%s->%s" % (mine, name))
check("★ 不变量 2b:domains 不 import app/usecases(只暴露域能力)",
      not sorted(set(violations_2b)), sorted(set(violations_2b)))

# ── 不变量 2c:usecases 不依赖 app 组装层 ───────────────────────────────
violations_2c = []
if os.path.isdir(os.path.join(BRAIN, "usecases")):
    for path in py_files("usecases"):
        mine = os.path.relpath(path, BRAIN)
        for name in imported_names(path):
            layers = module_layers.get(name.split(".")[0]) or []
            if "app" in layers:
                violations_2c.append("%s->%s" % (mine, name))
check("★ 不变量 2c:usecases 不 import app(写编排不碰组装层)",
      not sorted(set(violations_2c)), sorted(set(violations_2c)))

# ── 不变量 2d:扁平导入下模块名全局唯一 ────────────────────────────────
duplicates = {name: paths for name, paths in all_modules.items()
              if name != "__init__" and len(paths) > 1}
check("★ 不变量 2d:生产模块文件名全局唯一(_paths 扁平导入不遮蔽)",
      not duplicates, duplicates)

# ── 不变量 2e:usecase 不调 domain service 私有面 ──────────────────────
private_calls = []
if os.path.isdir(os.path.join(BRAIN, "usecases")):
    private_call = re.compile(r"\bservice\._[A-Za-z]\w*\(")
    for path in py_files("usecases"):
        text = open(path, encoding="utf-8", errors="replace").read()
        if private_call.search(text):
            private_calls.append(os.path.relpath(path, BRAIN))
check("★ 不变量 2e:usecases 不调用 domain service 私有方法",
      not private_calls, private_calls)

# ── 不变量 2f:Resources provider 归属 ─────────────────────────────────
# Desk Resource 同时组合 Context ref 词法、请求 principal 与 Storage Desk
# port,与 context_resources 同属边界组合,不是单域内的 store provider。
allowed_app_resources = {"board_resources.py", "context_resources.py", "desk_resources.py"}
app_resource_providers = {
    os.path.basename(path) for path in py_files("app")
    if os.path.basename(path).endswith("_resources.py")
}
misplaced_resources = sorted(app_resource_providers - allowed_app_resources)
check("★ 不变量 2f:单域 Resources provider 留在 domains,app 只放跨域组合",
      not misplaced_resources, misplaced_resources)

# ── 不变量 3:每个域要么有 _store 要么有 _adapter ────────────────────────
# ⚠️ 存量文件不改名(见设计章 §3 命名纪律),所以这条按**语义**判:
#    域内是否出现「持久化写」或「外部 authority 调用」的痕迹。
STORE_HINT = re.compile(r"oc_store|connect_closing|INSERT INTO|atomic_file|memory_space")
ADAPTER_HINT = re.compile(
    r"hermes_native|hermes_cli|subprocess\.run|_repo\.\w+_api|requests\.|httpx|OC_NOTEBOOK_DIR"
    # First-class citizens outside brain-mcp expose their runtime boundary
    # through the shared reflector.  That is an adapter, not an empty domain.
    r"|citizen_reflect")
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
    # ⚠️ 2026-08-08:`compact_context` / `promote_context` 已删。它们是 ADR 0100 M4 建的,
    #    但只打印清单、明确拒绝干活(「本机不执行搬运」),**除本闸外零调用者** ——
    #    也就是说它们唯一的存在理由是让本闸变绿。不变量 4 说的是「碰 ≥2 个域的**写**动作
    #    要有用例文件」,它们不写任何东西,按定义本就不该在这张清单里。
    #    真正承重的那半(孤儿闸)在 `context/api.py::orphan_errors()`,由
    #    `workitem_operations` 在关单路径上调 —— 那条留着。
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
