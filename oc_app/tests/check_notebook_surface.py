"""Provider-neutral Notebook Role and Contexture surface contract."""

import os
import tempfile
from unittest.mock import patch

from contexture import Principal
from contexture.core.model import SurfaceSelection
from contexture.core.model.root_selection import SelectedGraph
from contexture.server import compile_application

from oc_app.bootstrap.application import app
from oc_app.hosts.service.mcp import _principal_surface_ceiling


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-notebook-surface-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        compiled = compile_application(app)
    selected = SelectedGraph(
        compiled.index,
        SurfaceSelection.only(("notebook",)),
    )
    refs = tuple(ref for ref, _ in selected.walk())
    assert set(refs) >= {"notebook", "notebook/edit", "notebook/delete"}
    assert all(ref == "notebook" or ref.startswith("notebook/") for ref in refs)
    assert {compiled.index.ref_of(node) for node in selected.roots} == {"notebook"}
    notebook_principal = Principal(
        subject="external-notebook-agent",
        claims={"contexture_select": ["notebook"]},
    )
    assert _principal_surface_ceiling(notebook_principal) == SurfaceSelection.only(
        ("notebook",)
    )
    assert _principal_surface_ceiling(Principal(subject="legacy-hand")).names is None
    assert "team/notebook-gardener" not in {ref for ref, _ in compiled.index.walk()}
    assert "team/notebook-synthesizer" not in {ref for ref, _ in compiled.index.walk()}
    try:
        selected.find("team/architect")
    except Exception as error:
        assert "outside" in str(error)
    else:
        raise AssertionError("Notebook deep surface disclosed an unrelated Team profile")
    print("Notebook Contexture surface: provider-neutral Authority only PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
