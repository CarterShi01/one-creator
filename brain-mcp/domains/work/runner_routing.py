"""Legacy Brain facade for native WorkExecution placement policy.

Old callers retain their registration-shaped API during retirement, but policy
has one home under ``oc_app``.  This module is only an import boundary.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from oc_app.domains.work_execution.infrastructure.routing import filter_by_placement as _filter  # noqa: E402

_placements = lambda _role: []
_presence = None


def register_role_placements(fn):
    global _placements
    _placements = fn if callable(fn) else (lambda _role: [])


def register_presence(fn):
    global _presence
    _presence = fn if callable(fn) else None


def filter_by_placement(cards, *, owner=None, runner_id, executor, hand_ref, project,
                        owned_keys=None, nodes=None, policies=None):
    del owner
    if nodes is None and _presence is not None:
        try:
            nodes = _presence()
        except TypeError:
            nodes = _presence(None)
    if policies is None:
        # The legacy call path still registers its WorkItem policy projection
        # in Runner's compatibility module.  Native callers pass their policy
        # map explicitly and never take this branch.
        from runner.oc_runner import policy as legacy_policy
        policies = legacy_policy.policy_by_board()
    return _filter(cards, runner_id=runner_id, executor=executor, hand_ref=hand_ref,
                   project=project, placements_for_role=_placements, owned_keys=owned_keys,
                   nodes=nodes, policies=policies)


__all__ = ["filter_by_placement", "register_presence", "register_role_placements"]
