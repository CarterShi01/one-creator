#!/usr/bin/env python3
"""Runner component package is deterministic, isolated and disabled by default."""
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNNER / "package"))
from build_release import build  # noqa:E402


def main():
    with tempfile.TemporaryDirectory(prefix="oc-runner-release-") as temp:
        root = Path(temp)
        out = root / "release"
        build(out); first = (out / "runner.tar.gz").read_bytes(); build(out)
        assert first == (out / "runner.tar.gz").read_bytes()
        unpack = root / "unpack"; unpack.mkdir()
        with tarfile.open(out / "runner.tar.gz") as archive:
            archive.extractall(unpack)
        assert unpack.joinpath("payload/oc_runner/runtime_client.py").is_file()
        assert unpack.joinpath("payload/oc_runner/runtime_orchestration.py").is_file()
        assert unpack.joinpath("payload/oc_runner/drivers/omnigent.py").is_file()
        assert "canary-preflight" in unpack.joinpath(
            "payload/oc_runner/cli.py"
        ).read_text(encoding="utf-8")
        target = root / "home" / ".oc" / "runner"
        state = root / "home" / ".oc" / "installations" / "runner" / "user.json"
        config = root / "home" / ".oc" / "runner.yaml"
        command = [sys.executable, str(unpack / "apply.py"), "--root", str(target),
                   "--state", str(state), "--config", str(config)]
        first_apply = subprocess.run(command, check=True, text=True, capture_output=True)
        assert "applied" in first_apply.stdout and target.joinpath("oc_runner.py").is_file()
        assert target.joinpath("oc_runner", "presence.py").is_file()
        assert "enabled: false" in config.read_text(encoding="utf-8")
        assert "heartbeat_seconds: 30" in config.read_text(encoding="utf-8")
        config.write_text(config.read_text() + "# user-owned\n")
        second = subprocess.run(command, check=True, text=True, capture_output=True)
        assert "noop" in second.stdout and "# user-owned" in config.read_text()
        ledger = json.loads(state.read_text())
        assert ledger["config_created"] is True and ledger["config_digest"].startswith("sha256:")
        payload = target / "oc_runner.py"
        payload.write_text(payload.read_text() + "# local edit\n")
        refused = subprocess.run(command, text=True, capture_output=True)
        assert refused.returncode != 0 and "modified owned files" in refused.stderr
        package = json.loads((unpack / "package.json").read_text())
        assert package["authorization_default"] == "disabled"
        assert not any("team/" in item["path"] for item in package["files"])
    print("Runner managed-unit release selftest: all green")


if __name__ == "__main__":
    main()
