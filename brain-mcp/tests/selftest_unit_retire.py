#!/usr/bin/env python3
"""selftest_unit_retire — 关单退役:单元目录归档(ADR 0110 ①「板会真的消失」)。

## 它守的那个伤

ADR 0110 写「关单退役 = 整个目录 archive」,附录 A 据此判定 `live_boards()` 的补偿层
可以拆。但**实现里一直没有** —— 关单之后 unit 目录仍在原处,`known_boards()` 照样列出它,
于是**新后端继承了它本该治好的伤**(Hermes 没有删板原语 ⇒ 死板永不回落热路径)。

四条断言,每条都对着一个"错了不报错"的形状:

  ① 归档后 `units()` / `known_boards()` **真的**看不到它了(否则等于没归档)
  ② 归档后 `work://` ref **仍然解析得到**(ADR 0096「ref 是身份」——
     少了这条兜底,关一次单就把那件活的历史 ref 全打成死链)
  ③ 幂等:再归档一次不报错、不重复搬
  ④ 归档位已被占用时**响亮报错、不覆盖**(单元目录是那件活的全部产物)
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["OC_CARD_BACKEND"] = "backlog"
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

    # ── ① 归档后不再被列出 ────────────────────────────────────────────────
    res = MS.archive_unit(P, U)
    check("[①] 归档成功", res.get("ok"), res)
    check("[①] ★ `units()` 再也看不到它(死板真的退出热路径)",
          MS.units(P) == [OTHER], MS.units(P))

    # ── ② 但 ref 仍然解析得到(ADR 0096「ref 是身份」)──────────────────────
    resolved = MS.unit_dir(P, U)
    check("[②] ★ 归档后 `unit_dir` 仍解析得到(ref 不成死链)",
          os.path.isdir(resolved), resolved)
    check("[②] ★ 而且解析到的是归档位、内容还在",
          MS.ARCHIVE_DIR in resolved and os.path.isfile(os.path.join(resolved, "keep.md")),
          resolved)

    # ── ③ 幂等 ───────────────────────────────────────────────────────────
    again = MS.archive_unit(P, U)
    check("[③] 再归档一次:幂等,不报错", again.get("ok") and again.get("already"), again)

    # ── ④ 归档位被占用 → 响亮报错,不覆盖 ─────────────────────────────────
    os.makedirs(os.path.join(MS.project_dir(P), U), exist_ok=True)   # 同名单元又出现
    try:
        MS.archive_unit(P, U)
        check("[④] ★ 归档位已占用时不覆盖(响亮报错)", False, "居然没抛")
    except MS.MemorySpaceError as exc:
        check("[④] ★ 归档位已占用时不覆盖(响亮报错)", True, str(exc)[:60])

    # ── ⑤ 不存在的单元:返回 ok=False,不抛 ───────────────────────────────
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
