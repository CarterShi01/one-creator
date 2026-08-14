"""brain-mcp - the ref-scheme completeness gate -- a scheme must be present in all five places, or
none of them.

## Why this has to be exhaustive

`work://` was considered "shipped" the moment it landed in `workitem.schema.json`, yet none of its
three consumer surfaces were actually wired up:

| Location | Consequence |
|---|---|
| Context derived view `resources.read` | `read_schemes()` has no `work` -> `parse_ref()` returns None |
| `native/context/context_reader.py` handler table | `context_read("work://...")` always returns `not_found` |
| `kernel/boundary/egress.py::WORKITEM_REF_SCHEMES` | every new WorkItem's `work_unit_ref` in the cockpit is permanently null |

All three failures are silent. `egress.py` itself even carries a warning, written 160 lines further
down when `RECORD_REF_SCHEMES` was patched for `cron`: missing that one entry silently drops the ref,
and nobody ever audits an empty targets list to notice. The same trap, in the same file, was hit again
160 lines later.

That's the tell that this isn't a one-off oversight -- the action of "add a scheme to the whitelist"
simply has no gate behind it. This file is that gate.

## Which direction the check runs (don't flip it)

- The context-read scheme set is a subset of `WORKITEM_REF_SCHEMES`, not equal to it. The latter also
  contains `agent`/`goal`/`kanban`/`principal`/`workitem`/... ref families that aren't readable body
  content, and were never meant to have a reader handler.
- The context derived view is the source; the other four locations are consumers. Missing any consumer
  is a failure, and having an extra consumer is also a failure (that means something got implemented
  without being declared, which drifts the same way).
"""
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import _repo  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)


def _read(*parts):
    return open(os.path.join(*parts), encoding="utf-8", errors="replace").read()


def _module_src(name):
    filename = name + ".py"
    for dirpath, dirnames, filenames in os.walk(BRAIN):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        if filename in filenames:
            return _read(dirpath, filename)
    raise FileNotFoundError(filename)


# -- 1. Context ownership vs global Authority discovery -----------------------
api = _repo.context_api()
declared = set(api.read_schemes())
check("Context compatibility provider 只声明四个 scheme",
      declared == {"repo", "work", "runlog", "artifact"}, sorted(declared))
check("★ `work` 已登记(storage-convergence M1a)", "work" in declared, sorted(declared))

owned_templates = {t["uriTemplate"] for t in api.owned_templates("context")}
global_templates = {t["uriTemplate"] for t in api.templates() if t.get("uriTemplate")}
global_schemes = {uri.split("://", 1)[0] for uri in global_templates}
check("全局发现聚合 owner manifests，而非 Context 代管",
      {"memory", "desk", "notebook"} <= global_schemes
      and not {"memory://global/{name}", "desk://{principal}/{path}",
               "notebook://{path}"} & owned_templates,
      sorted(global_templates))

# -- 2. parse_ref recognizes every one of them ----------------------------------
# Each scheme gets one legitimate sample ref; if it doesn't parse, it isn't wired up. The samples
# are deliberately hand-written here instead of derived from the registry -- a derived sample would
# share the same assumptions as the parser, and the test wouldn't catch anything.
SAMPLES = {
    "repo": "repo://one-creator/docs/design/storage-plane.md",
    "work": "work://one-creator/wi_abc123-slug/context/spec.md",
    "memory": "memory://project/one-creator",
    "runlog": "runlog://one-creator/2026-08-07",
    "artifact": "artifact://wi_abc123/release",
    "desk": "desk://founder/notes/a.md",
}
SAMPLES["notebook"] = "notebook://notes/a.md"
discovery_schemes = declared | {"memory", "desk", "notebook"}
missing_sample = sorted(discovery_schemes - set(SAMPLES))
check("Context 与新增 Authority scheme 都有手写样例", not missing_sample, missing_sample)
unparsed = [s for s in sorted(discovery_schemes)
            if api.parse_ref(SAMPLES[s]) is None]
check("★ `parse_ref` 认得 Context 与新增 Authority scheme", not unparsed, unparsed)

# -- 3. context_reader's handler table -------------------------------------------
reader_src = _module_src("context_reader")
block = re.search(r"handlers\s*=\s*\{(.*?)\n\s*\}", reader_src, re.S)
handled = set(re.findall(r'"([a-z][a-z0-9+.-]*)"\s*:', block.group(1))) if block else set()
check("找得到 handler 表", bool(block))
check("★ 每个已声明 scheme 都有 reader handler",
      not (declared - handled), sorted(declared - handled))
check("没有实现了却没声明的 handler(那是反向漂移)",
      not (handled - declared), sorted(handled - declared))

# -- 4. egress whitelist ---------------------------------------------------------
sys.path.insert(0, os.path.join(BRAIN, "kernel", "boundary"))
import egress as W  # noqa: E402

check("★ context read scheme ⊆ WORKITEM_REF_SCHEMES(单向,不是相等)",
      not (declared - set(W.WORKITEM_REF_SCHEMES)),
      sorted(declared - set(W.WORKITEM_REF_SCHEMES)))

# -- 5. MCP Resource decorators match exactly -----------------------------------
# Same discipline as validator rule 12 in `context/api.py`, but checked in the opposite direction:
# that one checks "does every registry template appear in the api"; this one checks "does every
# scheme have at least one resource."
resources_src = _module_src("context_resources_api")
exposed = set(re.findall(r'@mcp\.resource\("([a-z][a-z0-9+.-]*)://', resources_src))
check("★ Context decorator 与自己四个 scheme 精确一致",
      exposed == declared | {"context"}, sorted(exposed))
for uri in sorted(owned_templates):
    check("uriTemplate 逐字出现在 resources_api:%s" % uri, uri in resources_src)
for owner_module, scheme in (("memory_resources_api", "memory"),
                             ("desk_resources_api", "desk"),
                             ("notebook_resources_api", "notebook")):
    source = _module_src(owner_module)
    decorator = '@mcp.resource("%s://' % scheme
    check("%s scheme 只由自己的 Resource API 暴露" % scheme,
          decorator in source and decorator not in resources_src)

# -- 6. Negative syntax cases: traversal and malformed refs must all come back None (fail-closed
#    looks the same either way) --------------------------------------------------
#    `work://p/notaunit/spec.md` is deliberately not tested here -- it's syntactically legal
#    (`{path}` is intentionally permissive, see _PATTERNS), and the unit-name check is a layout
#    concern that belongs to `memory_space.parse_work_ref`'s second pass (already covered in case 7).
#    The division of labor: this syntax pass guards the registry whitelist and path traversal, the
#    layout pass guards unit names. Merging the two would force `{path}` to narrow, which would
#    silently reject real documents whose filenames contain non-ASCII characters.
BAD = ["work://one-creator/../etc/passwd", "work://one-creator",
       "work://ONE/wi_a-b", "repo://one-creator", "nosuch://a/b"]
leaked = [b for b in BAD if api.parse_ref(b) is not None]
check("★ 负例一律 None(穿越 / 非法单元 / 未注册 scheme 同貌)", not leaked, leaked)

# -- 7. memory_space's second pass (layout) and parse_ref's first pass (syntax) neither overlap
#    nor leave a gap --------------------------------------------------------------
sys.path.insert(0, os.path.join(BRAIN, "domains", "memory"))
import memory_space as MS  # noqa: E402

# Isolated-test pin: production composition resolves this through Storage.
_MEMORY_ROOT = tempfile.mkdtemp(prefix="oc-ref-schemes-")
os.environ["OC_MEMORY_ROOT"] = _MEMORY_ROOT

check("memory_space 认单元 ref", MS.parse_work_ref("work://one-creator/wi_a-b") ==
      ("one-creator", "wi_a-b", ""))
check("memory_space 认单元内文件",
      MS.parse_work_ref("work://one-creator/wi_a-b/context/spec.md") ==
      ("one-creator", "wi_a-b", "context/spec.md"))
check("memory_space 挡穿越", MS.parse_work_ref("work://one-creator/wi_a-b/../x") is None)
check("memory_space 挡非单元", MS.parse_work_ref("work://one-creator/notaunit") is None)
check("memory_space.resolve 落在根内",
      (MS.resolve("work://one-creator/wi_a-b") or "").startswith(os.path.abspath(MS.root())))

print(f"\nref scheme selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
