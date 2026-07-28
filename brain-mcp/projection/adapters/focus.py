"""brain-mcp · projection/adapters/focus — 焦点只读适配器(FIELD-MAP §1.1 / §2.1)。

**唯一没有系统真相源的一块**。设计 §6.2 自己写了"手动数据(焦点/不做清单)= 人工 commit",
落点定在 `goal/core/focus.yaml`(创始人定,2026-07-25)。

文件不存在 → 抛错,由 probe 兜成 `ok:false`,**前端据此做空态**,不许拿假数据占位。
"""
import os

import _repo

# ★ 2026-07-28:焦点声明从 `dumper/focus.yaml` 搬到 `goal/core/focus.yaml` ——
#   它是创始人手写的**声明**,与 goals.yaml / areas.yaml 同族,不该住投影层。
#   注意用 `_repo.REPO`(仓库根)而不是 `_repo.HERE`(= brain-mcp/):
#   搬迁时若只改 docstring 不改这行,本源会永久 FileNotFoundError。
PATH = os.path.join(_repo.REPO, "goal", "core", "focus.yaml")

_KEYS = ("main_thread", "week_top", "not_doing")


def read(path=None):
    import yaml
    p = path or PATH
    if not os.path.isfile(p):
        raise FileNotFoundError(f"focus.yaml 不存在:{p}(见 FIELD-MAP §2.1)")
    with open(p, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    out = {}
    for k in _KEYS:                       # 显式 pick,多余的键进不去
        v = raw.get(k)
        if isinstance(v, (list, tuple)):
            out[k] = [str(x)[:200] for x in v][:10]
        elif v is not None:
            out[k] = str(v)[:200]
        else:
            out[k] = [] if k != "main_thread" else ""
    return out
