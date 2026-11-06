"""Generic Desk snapshot roundtrip and fail-closed boundaries."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from storage import FileStore

spec = importlib.util.spec_from_file_location("desk_backup", Path(__file__).with_name("backup_snapshot.py"))
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)

def main():
    with tempfile.TemporaryDirectory(prefix="desk-snapshot-", dir="/tmp") as directory:
        root = Path(directory)
        storage = root / "storage"
        desk = FileStore(storage / "durable/git/desk")
        desk.write("keep.txt", b"keep")
        snapshot, target = root / "snapshot", root / "restored"
        assert backup.main(["--storage-root", str(storage), "--channel", "desk",
            "--output", str(snapshot), "--create"]) == 0
        assert backup.main(["--snapshot", str(snapshot), "--restore-target", str(target), "--restore"]) == 0
        assert (target / "keep.txt").read_bytes() == b"keep"
        assert not (snapshot / "payload/.oc-storage/write.lock").exists()
        assert backup.main(["--storage-root", str(storage), "--channel", "desk",
            "--output", str(storage / "forbidden"), "--create"]) == 1
        (snapshot / "payload/keep.txt").write_bytes(b"tampered")
        assert backup.main(["--snapshot", str(snapshot), "--verify"]) == 1
    print("Generic Desk snapshot roundtrip, lock exclusion, internal path and tamper gates pass")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())