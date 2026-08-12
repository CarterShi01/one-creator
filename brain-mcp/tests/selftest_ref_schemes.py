"""brain-mcp · **the ref-scheme completeness gate** -- a scheme is either wired into all
five places, or it should be wired into none of them.

## Why this has to be exhaustive

`work://` was considered "shipped" the moment it landed in `workitem.schema.json`, while
none of its three consumer sites had been wired up:

| Site | Consequence |
|---|---|
| Context derived view `resources.read` | `read_schemes()` has no `work` -> `parse_ref()` returns None |
| `native/context/context_reader.py` handler table | `context_read("work://...")` always returns `not_found` |
| `kernel/boundary/egress.py::WORKITEM_REF_SCHEMES` | every new WorkItem's `context_ref` in the cockpit is permanently null |

All three failures are **completely silent**. And `egress.py` itself, about 160 lines
further down, already carries a warning written when `RECORD_REF_SCHEMES` was backfilled
for `cron`: "missing this entry silently drops that ref... and nobody ever audits an
entry with empty targets" -- **the same trap, in the same file, hit again 160 lines
later**.

That's not an individual oversight -- it means the action of "add a scheme to the
whitelist" has no gate at all. This file is that gate.

## Which direction the check runs (don't flip it)

- **context read scheme is a subset of WORKITEM_REF_SCHEMES**, not equal to it. The
  latter also includes ref families like `agent`/`goal`/`kanban`/`principal`/`workitem`/...
  that aren't readable-body-carrying refs to begin with, and were never supposed to have
  a reader handler.
- The Context derived view is the **source**; the other four sites are **consumers**.
  Missing any consumer fails the gate; having an extra consumer also fails it (that means
  "implemented but never declared," which drifts the same way).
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


# -- 1. source: Context read templates -----------------------------------------
api = _repo.context_api()
declared = set(api.read_schemes())
check("Context derived view 至少声明了 5 个 scheme", len(declared) >= 5, sorted(declared))
check("★ `work` 已登记(storage-convergence M1a)", "work" in declared, sorted(declared))

templates = {t["uriTemplate"] for t in api.templates() if t.get("uriTemplate")}

# -- 2. parse_ref recognizes every one of them ----------------------------------
# Give each scheme one legal example; if parse can't handle it, it isn't wired up.
# The examples are deliberately hand-written here rather than derived from the
# registry -- a derived example would share the same assumptions as the parser,
# which would defeat the point of testing it.
SAMPLES = {
    "repo": "repo://one-creator/docs/design/storage-plane.md",
    "work": "work://one-creator/wi_abc123-slug/context/spec.md",
    "memory": "memory://project/one-creator",
    "runlog": "runlog://one-creator/2026-08-07",
    "artifact": "artifact://wi_abc123/release",
    "desk": "desk://founder/notes/a.md",
}
missing_sample = sorted(declared - set(SAMPLES))
check("每个已声明 scheme 都有样例(加 scheme 要同步加样例)", not missing_sample, missing_sample)
unparsed = [s for s in sorted(declared & set(SAMPLES)) if api.parse_ref(SAMPLES[s]) is None]
check("★ `parse_ref` 认得每一个已声明 scheme", not unparsed, unparsed)

# -- 3. context_reader's handler table -------------------------------------------
reader_src = _module_src("context_reader")
block = re.search(r"handlers\s*=\s*\{(.*?)\n\s*\}", reader_src, re.S)
handled = set(re.findall(r'"([a-z][a-z0-9+.-]*)"\s*:', block.group(1))) if block else set()
check("找得到 handler 表", bool(block))
check("★ 每个已声明 scheme 都有 reader handler",
      not (declared - handled), sorted(declared - handled))
check("没有实现了却没声明的 handler(那是反向漂移)",
      not (handled - declared), sorted(handled - declared))

# -- 4. egress whitelist -----------------------------------------------------------
sys.path.insert(0, os.path.join(BRAIN, "kernel", "boundary"))
import egress as W  # noqa: E402

check("★ context read scheme ⊆ WORKITEM_REF_SCHEMES(单向,不是相等)",
      not (declared - set(W.WORKITEM_REF_SCHEMES)),
      sorted(declared - set(W.WORKITEM_REF_SCHEMES)))

# -- 5. MCP Resource decorators match exactly ------------------------------------
# Same discipline as `context/api.py`'s validator rule 12, but checked in the
# opposite direction: that one checks "does every registry template appear in the
# api"; this one checks "does every scheme have at least one resource."
resources_src = _module_src("context_resources_api")
exposed = set(re.findall(r'@mcp\.resource\("([a-z][a-z0-9+.-]*)://', resources_src))
check("★ 每个已声明 scheme 都有 @mcp.resource",
      not (declared - exposed), sorted(declared - exposed))
for uri in sorted(templates):
    check("uriTemplate 逐字出现在 resources_api:%s" % uri, uri in resources_src)

# -- 6. syntax negative cases: traversal and malformed refs all return None
#    (indistinguishable from fail-closed) ------------------------------------------
# `work://p/notaunit/spec.md` deliberately does NOT appear here -- it's
#    syntactically legal (`{path}` is deliberately permissive, see _PATTERNS); the
#    unit name is a layout-level check that belongs to the second pass in
#    `memory_space.parse_work_ref` (already covered by case 7). The division of
#    labor: this syntax pass guards the registry whitelist and path traversal,
#    while the layout pass guards unit names. Merging them would force `{path}` to
#    be narrowed, which would silently reject real documents that have non-ASCII
#    filenames.
BAD = ["work://one-creator/../etc/passwd", "work://one-creator",
       "work://ONE/wi_a-b", "repo://one-creator", "nosuch://a/b"]
leaked = [b for b in BAD if api.parse_ref(b) is not None]
check("★ 负例一律 None(穿越 / 非法单元 / 未注册 scheme 同貌)", not leaked, leaked)

# -- 7. memory_space's second pass (layout) and parse_ref's first pass (syntax) neither overlap nor leave a gap --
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
