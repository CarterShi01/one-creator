"""Runtime stays free of Architecture while the independent view is active."""

import os
import tempfile
from unittest.mock import patch

from contexture.server.application import compile_application

from oc_app.architecture import compile_architecture
from oc_app.bootstrap.application import app


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-architecture-domain-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        compiled = compile_application(app)
    refs = {ref for ref, _node in compiled.index.walk()}
    assert "architecture" not in refs
    assert "architecture/brain" not in refs
    assert "architecture/search" not in refs
    assert "architecture/inspect" not in refs
    assert "brain" not in {prompt.name for prompt in app.prompts}
    architecture = compile_architecture()
    architecture_refs = {ref for ref, _node in architecture.index.walk()}
    assert "one-creator-system" in architecture_refs
    assert "one-creator-system/brain" in architecture_refs
    assert "one-creator-business" in architecture_refs
    assert "one-creator-business/project" in architecture_refs
    assert "one-creator-business/work" in architecture_refs
    # OC runs no automation or schedule; Agent-side automations are Resident records.
    assert "one-creator-business/automation" not in architecture_refs
    assert "one-creator-business/schedule" not in architecture_refs
    assert "one-creator-business/legacy-work-compatibility" not in architecture_refs
    assert "one-creator-business/project" not in refs
    assert not architecture.index.is_bound


def main() -> int:
    check()
    print("oc_app Architecture boundary: absent from Runtime, active on independent Index")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
