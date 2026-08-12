"""brain-mcp - four structural invariants (see
docs/design/brain-mcp-architecture.md sec 8).

KNOWN_VIOLATIONS must stay empty: the four structural invariants are a
line of defense, not a ledger of accepted debt.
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
    """Module name in the directory -> which subdirectory it belongs to."""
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
    """Module name in the directory -> list of paths relative to brain-mcp."""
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


# -- Known violations: each entry states which phase will fix it --------------------------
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

# -- Invariant 1: kernel never imports domains / usecases --------------------------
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

# -- Invariant 2: domains/A never imports domains/B --------------------------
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

# -- Invariant 2b: domains never depend back on app/usecases --------------------------
violations_2b = []
for path in py_files("domains"):
    mine = os.path.relpath(path, BRAIN)
    for name in imported_names(path):
        layers = module_layers.get(name.split(".")[0]) or []
        if "app" in layers or "usecases" in layers:
            violations_2b.append("%s->%s" % (mine, name))
check("★ 不变量 2b:domains 不 import app/usecases(只暴露域能力)",
      not sorted(set(violations_2b)), sorted(set(violations_2b)))

# -- Invariant 2c: usecases never depend on the app assembly layer --------------------------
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

# -- Invariant 2d: module names are globally unique under flat imports --------------------------
duplicates = {name: paths for name, paths in all_modules.items()
              if name != "__init__" and len(paths) > 1}
check("★ 不变量 2d:生产模块文件名全局唯一(_paths 扁平导入不遮蔽)",
      not duplicates, duplicates)

# -- Invariant 2e: usecases never call a domain service's private surface --------------------------
private_calls = []
if os.path.isdir(os.path.join(BRAIN, "usecases")):
    private_call = re.compile(r"\bservice\._[A-Za-z]\w*\(")
    for path in py_files("usecases"):
        text = open(path, encoding="utf-8", errors="replace").read()
        if private_call.search(text):
            private_calls.append(os.path.relpath(path, BRAIN))
check("★ 不变量 2e:usecases 不调用 domain service 私有方法",
      not private_calls, private_calls)

# -- Invariant 2f: Resources provider ownership --------------------------
# Desk Resource composes Context ref lexical parsing, the request
# principal, and the Storage Desk port together; it belongs alongside
# context_resources as a boundary-layer composition, not a single
# domain's store provider.
allowed_app_resources = {"board_resources.py", "context_resources.py", "desk_resources.py"}
app_resource_providers = {
    os.path.basename(path) for path in py_files("app")
    if os.path.basename(path).endswith("_resources.py")
}
misplaced_resources = sorted(app_resource_providers - allowed_app_resources)
check("★ 不变量 2f:单域 Resources provider 留在 domains,app 只放跨域组合",
      not misplaced_resources, misplaced_resources)

# -- Invariant 3: every domain has either a _store or an _adapter --------------------------
# Warning: existing files are not being renamed (see the naming
# discipline in design doc sec 3), so this check is **semantic**:
# whether traces of "persistent writes" or "external authority calls"
# appear anywhere in the domain.
STORE_HINT = re.compile(r"oc_store|connect_closing|INSERT INTO|atomic_file|memory_space")
ADAPTER_HINT = re.compile(
    r"hermes_native|hermes_cli|subprocess\.run|_repo\.\w+_api|requests\.|httpx|OC_NOTEBOOK_DIR"
    # First-class citizens outside brain-mcp expose their runtime boundary
    # through the shared reflector.  That is an adapter, not an empty domain.
    r"|citizen_reflect")
EMPTY_OK = {"goal", "infra", "usage"}          # view gets added in W5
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

# -- Invariant 4: a write action touching >= 2 domains needs a usecase file --------------------------
usecase_dir = os.path.join(BRAIN, "usecases")
if os.path.isdir(usecase_dir):
    have = {f[:-3] for f in os.listdir(usecase_dir) if f.endswith(".py")}
    # Warning: `compact_context` / `promote_context` have been deleted.
    #    They only printed a checklist and explicitly refused to do any
    #    work ("this machine does not perform the move"), and had
    #    **zero callers besides this gate** -- meaning their only
    #    reason to exist was to make this gate pass. Invariant 4 is
    #    about write actions touching >= 2 domains needing a usecase
    #    file; these wrote nothing at all, so by definition they never
    #    belonged on this list. The half that actually carries weight
    #    (the orphan gate) lives in `context/api.py::orphan_errors()`,
    #    called by `workitem_operations` on the ticket-close path --
    #    that one stays.
    expected = {"open_work", "plan_work", "accept_work", "abandon_work", "pull_next",
                "report_work", "respond_pending", "deposit_learning", "harvest_work",
                "declare", "onboard_user"}
    missing_usecases = sorted(
        name for name in expected - have if "usecases:%s" % name not in KNOWN_VIOLATIONS)
    check("★ 不变量 4:11 个用例都有文件", not missing_usecases, missing_usecases)
else:
    print("SKIP 不变量 4:usecases/ 尚未建立(W5)")

# -- debt visibility --------------------------------------------------------
print("\n已知违规(%d 条,各归其阶段修):" % len(KNOWN_VIOLATIONS))
for key, why in sorted(KNOWN_VIOLATIONS.items()):
    print("  · %s —— %s" % (key, why))

print(f"\narchitecture selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
