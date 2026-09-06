"""Check the dedicated Notebook Hermes binding and fail-closed profile."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile


def main() -> int:
    from gateway.config import PlatformConfig
    from hermes.instances.notebook.service import (
        NotebookAgentApi, ensure_instance_home, load_instance_environment,
        materialize_instance_model, validate_instance_profile,
    )

    with tempfile.TemporaryDirectory(prefix="notebook-hermes-check-") as raw:
        root = Path(raw)
        home = root / "home"
        ensure_instance_home(home, Path(__file__).with_name("config.example.yaml"))
        (home / ".env").write_text("HERMES_MODEL_API_KEY=fixture-key\n", encoding="utf-8")
        os.environ.pop("HERMES_MODEL_API_KEY", None)
        os.environ["OC_NOTEBOOK_MODEL"] = "fixture-model"
        os.environ["OC_NOTEBOOK_MODEL_BASE_URL"] = "http://fixture-model-api.test/v1"
        assert load_instance_environment(home) == (home / ".env",)
        assert materialize_instance_model(home) == home / "config.yaml"
        rendered = (home / "config.yaml").read_text(encoding="utf-8")
        assert "default: fixture-model" in rendered
        assert "base_url: http://fixture-model-api.test/v1" in rendered
        assert "fixture-key" not in rendered
        assert validate_instance_profile(home) == home / "config.yaml"

        adapter = NotebookAgentApi(
            PlatformConfig(enabled=True, extra={
                "host": "127.0.0.1", "port": 0,
                "key": "notebook-test-key-with-at-least-thirty-two-bytes",
            }),
            root / "receipts", workspaces=root / "workspaces",
        )
        valid, _ = adapter.validate_run({
            "session_id": "oc_notebook_" + "1" * 32,
            "source": "oc-notebook-cockpit", "input": "find my note",
            "toolsets": ["oc-app"],
        })
        assert valid
        escaped, _ = adapter.validate_run({
            "session_id": "oc_notebook_" + "1" * 32,
            "source": "oc-notebook-cockpit", "input": "find my note",
            "toolsets": ["oc-app", "file"], "workspace": "/notebook",
        })
        assert not escaped

    print("Notebook Hermes: deep Contexture surface and MCP-only run binding PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
