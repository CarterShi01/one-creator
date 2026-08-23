import tempfile
from pathlib import Path

from distribution import admission


def main() -> int:
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "ledger.json"
        first = admission.issue("mac", owner="alice", path=path)
        assert first["token"] not in path.read_text() and len(admission.list_for_owner("alice", path=path)) == 1
        second = admission.issue("mac", owner="alice", path=path)
        assert len(admission.export_public(path=path)["principals"]) == 1
        assert not admission.revoke_for_owner("mac", owner="bob", path=path)
        assert admission.revoke_for_owner("mac", owner="alice", path=path)
        assert not admission.export_public(path=path)["principals"] and first["token"] != second["token"]
    print("distribution admission: one-time owner-scoped Hand credentials pass")
    return 0


if __name__ == "__main__": raise SystemExit(main())
