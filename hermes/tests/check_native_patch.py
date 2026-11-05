"""Owner-run locked upstream hook validation; no source checkout or model run."""
from pathlib import Path
import subprocess
import tempfile
import urllib.request
import tarfile
import io


def main():
    root = Path(__file__).resolve().parents[2]
    url = "https://codeload.github.com/NousResearch/hermes-agent/tar.gz/29112bef099274229cadff79cdff7bf7b99c4b77"
    with urllib.request.urlopen(url, timeout=60) as response:
        archive = tarfile.open(fileobj=io.BytesIO(response.read()), mode="r:gz")
    prefix = archive.getnames()[0].split("/")[0] + "/"
    with tempfile.TemporaryDirectory(prefix="hermes-hook-") as folder:
        checkout = Path(folder)
        path = checkout / "gateway/platforms/api_server_runs.py"
        path.parent.mkdir(parents=True)
        path.write_bytes(archive.extractfile(prefix + "gateway/platforms/api_server_runs.py").read())
        test = checkout / "tests/gateway/test_api_server_runs.py"
        test.parent.mkdir(parents=True)
        test.write_bytes(archive.extractfile(prefix + "tests/gateway/test_api_server_runs.py").read())
        for name in ("cron/executions.py", "cron/scheduler.py", "hermes_cli/config.py", "hermes_cli/env_loader.py", "agent/secret_scope.py"):
            target = checkout / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(prefix + name).read())
        import yaml
        lock = yaml.safe_load((root / "hermes/build/agent/source.lock.yaml").read_text())
        assert lock["commit"] == "29112bef099274229cadff79cdff7bf7b99c4b77"
        for relative in lock["patches"]:
            normalized = checkout / "input.patch"
            normalized.write_bytes((root / relative).read_bytes().replace(b"\r\n", b"\n"))
            subprocess.run(["git", "--no-pager", "apply", str(normalized)],
                           cwd=checkout, check=True)
        text = path.read_text()
        compile(text, str(path), "exec")
        start, end = text.index("def _set_run_status("), text.index("def _make_run_event_callback(")
        assert "observe(current)" in text[start:end]
        adapter = archive.extractfile(prefix + "gateway/platforms/api_server.py").read().decode()
        entry = archive.extractfile(prefix + "hermes_cli/main.py").read().decode()
        assert "def main(" in entry and "gateway" in entry
        assert "api_server_runs" in adapter and "_set_run_status" in adapter
        for line in adapter.splitlines():
            if "_set_run_status" in line:
                print("NATIVE_BINDING", line.strip())
        # Invoke the real patched function against a fake adapter, never an agent.
        import ast
        import os
        import sys
        import time
        sys.path.insert(0, str(root))
        tree = ast.parse(text)
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_set_run_status")
        import logging
        namespace = {"os": os, "time": time, "Dict": dict, "Any": object,"logger":logging.getLogger("fixture")}
        exec(compile(ast.Module(body=[function], type_ignores=[]), "native-hook", "exec"), namespace)
        class Fake:
            _run_statuses = {}
            _run_idempotency_ids = set()
        from unittest.mock import patch
        from hermes.reported import EvidenceOutbox
        with patch.dict(os.environ, {"HERMES_NATIVE_REPORT_STATE": str(checkout / "receipts"), "HERMES_INSTANCE": "conversation"}):
            native = Fake()
            namespace["_set_run_status"](native, "run_fixture", "running", session_id="original-session")
            namespace["_set_run_status"](native, "run_fixture", "completed", output="never-upload", usage={"total_tokens": 7})
            events = EvidenceOutbox(checkout / "receipts/provider-evidence.sqlite3", "hermes-mock", "conversation").pending()
            assert [e["kind"] for e in events] == ["definition", "run", "run"]
            assert "never-upload" not in str(events)
        from hermes.tests.native_safety_fixture import verify
        verify(checkout)
        archive.close()
        print("LOCKED_NATIVE_PATCH_PASS")


if __name__ == "__main__":
    main()