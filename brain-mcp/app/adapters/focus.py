"""brain-mcp · projection/adapters/focus — read-only adapter over focus data.

**The one piece with no system source of truth.** The design doc itself
says manual data (focus / not-doing list) means a human commit; that data
lives at `oc_app/domains/goal/infrastructure/declaration_data/focus.yaml`, a location the founder chose.

Missing file -> raises, which `probe` catches and turns into `ok:false`;
**the frontend renders an empty state from that** — never substitute
fake data as a placeholder.
"""
import os

import _repo

# The focus declaration moved from `dumper/focus.yaml` to
# `oc_app/domains/goal/infrastructure/declaration_data/focus.yaml` -- it is a founder-authored declaration, in the
# same family as goals.yaml / areas.yaml, and doesn't belong in the
# projection layer. Note this uses `_repo.REPO` (the repo root), not
# `_repo.HERE` (= brain-mcp/): if a future move only updates the
# docstring and not this path, this source breaks with a permanent
# FileNotFoundError.
PATH = os.path.join(_repo.REPO, "oc_app", "domains", "goal", "infrastructure", "declaration_data", "focus.yaml")

_KEYS = ("main_thread", "week_top", "not_doing")


def read(path=None):
    import yaml
    p = path or PATH
    if not os.path.isfile(p):
        raise FileNotFoundError(f"focus.yaml 不存在:{p}(见 FIELD-MAP §2.1)")
    with open(p, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    out = {}
    for k in _KEYS:                       # explicit pick -- extra keys never make it through
        v = raw.get(k)
        if isinstance(v, (list, tuple)):
            out[k] = [str(x)[:200] for x in v][:10]
        elif v is not None:
            out[k] = str(v)[:200]
        else:
            out[k] = [] if k != "main_thread" else ""
    return out
