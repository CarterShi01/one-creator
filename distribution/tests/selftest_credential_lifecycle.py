#!/usr/bin/env python3
"""Client revokes a workload before forgetting its private credential."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from distribution.client.credential_lifecycle import revoke
from distribution.client.state import ClientLayout
from distribution.client.state.layout import atomic_private_write


class Response:
    def __enter__(self): return self
    def __exit__(self, *_args): return None
    def read(self): return b'{"ok":true}'


def main() -> int:
    with tempfile.TemporaryDirectory() as temporary:
        layout = ClientLayout(Path(temporary) / "client").ensure()
        atomic_private_write(layout.root / "app-base-url", b"https://oc.example\n")
        atomic_private_write(layout.root / "credentials" / "client-device", b"manager\n")
        atomic_private_write(layout.root / "credentials" / "hands" / "claude-code", b"hand\n")
        atomic_private_write(layout.root / "targets.json", b'["claude-code", "mcp"]')
        atomic_private_write(
            layout.root / "credentials" / "architecture" / "codex", b"architecture\n"
        )
        atomic_private_write(layout.root / "credentials" / "index.json", json.dumps({
            "schema": "oc.client-credentials/1",
            "credentials": {
                "client-device": {"kind": "client", "label": "laptop-client"},
                "claude-code": {"kind": "hand", "label": "laptop-cc"},
                "architecture/codex": {
                    "kind": "architecture", "label": "laptop-architecture",
                },
            },
        }).encode())
        captured = []
        def opened(request, timeout):
            captured.append((request.full_url, request.headers, request.method, timeout))
            return Response()
        with patch("urllib.request.urlopen", opened):
            result = revoke("claude-code", layout=layout)
        assert result["state"] == "revoked"
        assert not (layout.root / "credentials" / "hands" / "claude-code").exists()
        index = json.loads((layout.root / "credentials" / "index.json").read_text())
        assert "claude-code" not in index["credentials"] and "client-device" in index["credentials"]
        assert json.loads((layout.root / "targets.json").read_text()) == ["mcp"]
        assert captured[0][0].endswith("/v1/account/credentials/hand/laptop-cc")
        assert captured[0][1]["Authorization"] == "Bearer manager"
        with patch("urllib.request.urlopen", opened):
            result = revoke("architecture/codex", layout=layout)
        assert result["state"] == "revoked"
        assert not (layout.root / "credentials" / "architecture" / "codex").exists()
        assert captured[1][0].endswith(
            "/v1/account/credentials/architecture/laptop-architecture"
        )
    print("OC Client credential lifecycle: revoke-before-forget passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
