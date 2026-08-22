"""WorkItem ledger anchor and acknowledgement invariants."""

from __future__ import annotations

from oc_app.domains.workitem.models import LedgerEntry, validate_anchors


def main() -> int:
    entry = LedgerEntry(ref="success:0", verdict="broken", one_line="Install path failed.", acked=True, at="t")
    validate_anchors([entry], success_criteria=["Users install it."], constraints=[])
    try:
        validate_anchors([entry.model_copy(update={"ref": "success:1"})], success_criteria=["Users install it."], constraints=[])
    except ValueError:
        pass
    else:
        raise AssertionError("unanchored ledger entry was accepted")
    try:
        LedgerEntry(ref="constraint:0", verdict="met", one_line="x", acked=True, at="t")
    except ValueError:
        pass
    else:
        raise AssertionError("non-broken acknowledgement was accepted")
    print("oc_app WorkItem ledger: anchoring and ack invariant pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
