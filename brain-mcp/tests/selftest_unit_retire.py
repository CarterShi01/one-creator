#!/usr/bin/env python3
"""selftest_unit_retire -- retiring a closed WorkItem's unit directory via
archiving, so that its board really disappears.

## The wound this guards

The design decision was: closing a WorkItem's unit means archiving its
entire directory, and once that's true, the compensating filter layer in
`live_boards()` can be removed. But **the implementation never actually
did the archiving** -- after closing a unit, its directory stayed right
where it was, and `known_boards()` kept listing it. The new backend then
inherited exactly the wound it was supposed to have healed (Hermes has no
primitive for deleting a board, so a dead board never falls back out of
the hot path).

Four assertions, each targeting a shape of bug that would otherwise fail
silently:

  1. After archiving, `units()` / `known_boards()` **actually** stop
     seeing it (otherwise the archive didn't really happen)
  2. After archiving, the `work://` ref **still resolves** ("a ref is an
     identity" -- without this guarantee, closing a unit would turn
     every historical reference to that piece of work into a dead link)
  3. Idempotent: archiving the same unit again doesn't error and doesn't
     move it a second time
  4. If the archive destination is already occupied, this **fails
     loudly and never overwrites** (the unit directory is the entire
     record of that piece of work)
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import memory_space as MS  # noqa: E402

results = []
P, U, OTHER = "proj", "wi_dead", "wi_live"


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


def main():
    tmp = tempfile.mkdtemp(prefix="oc-retire-")
    os.environ["OC_MEMORY_ROOT"] = tmp

    for unit in (U, OTHER):
        os.makedirs(os.path.join(MS.project_dir(P), unit), exist_ok=True)
    marker = os.path.join(MS.unit_dir(P, U), "keep.md")
    with open(marker, "w", encoding="utf-8") as fh:
        fh.write("这件活的产物")

    check("[准备] 两个活单元都在", sorted(MS.units(P)) == [U, OTHER] or
          sorted(MS.units(P)) == sorted([U, OTHER]), MS.units(P))

    # -- 1. no longer listed after archiving --
    res = MS.archive_unit(P, U)
    check("[①] 归档成功", res.get("ok"), res)
    check("[①] ★ `units()` 再也看不到它(死板真的退出热路径)",
          MS.units(P) == [OTHER], MS.units(P))

    # -- 2. but the ref still resolves ("a ref is an identity") --
    resolved = MS.unit_dir(P, U)
    check("[②] ★ 归档后 `unit_dir` 仍解析得到(ref 不成死链)",
          os.path.isdir(resolved), resolved)
    check("[②] ★ 而且解析到的是归档位、内容还在",
          MS.ARCHIVE_DIR in resolved and os.path.isfile(os.path.join(resolved, "keep.md")),
          resolved)

    # -- 3. idempotent --
    again = MS.archive_unit(P, U)
    check("[③] 再归档一次:幂等,不报错", again.get("ok") and again.get("already"), again)

    # -- 4. archive destination already occupied -> fail loudly, no overwrite --
    os.makedirs(os.path.join(MS.project_dir(P), U), exist_ok=True)   # a unit with the same name reappears
    try:
        MS.archive_unit(P, U)
        check("[④] ★ 归档位已占用时不覆盖(响亮报错)", False, "居然没抛")
    except MS.MemorySpaceError as exc:
        check("[④] ★ 归档位已占用时不覆盖(响亮报错)", True, str(exc)[:60])

    # -- 5. nonexistent unit: returns ok=False, doesn't raise --
    missing = MS.archive_unit(P, "wi_never")
    check("[⑤] 不存在的单元 → ok=False 而不是抛", missing.get("ok") is False, missing)

    shutil.rmtree(tmp, ignore_errors=True)
    ok, n = sum(results), len(results)
    print("\n== %d/%d checks passed ==" % (ok, n))
    if ok != n:
        return 1
    print("✅ 关单退役:板真的消失、ref 仍解析、幂等、不覆盖。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
