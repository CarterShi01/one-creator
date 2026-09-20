"""Terminal Notebook role set and Contexture 0.13 deep-surface contract."""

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
        SurfaceSelection.only(("notebook", "team/notebook-editor")),
    )
    refs = tuple(ref for ref, _ in selected.walk())
    assert set(refs) >= {"notebook", "team/notebook-editor", "notebook/edit", "notebook/delete"}
    assert all(
        ref == "team/notebook-editor" or ref == "notebook" or ref.startswith("notebook/")
        for ref in refs
    )
    assert {compiled.index.ref_of(node) for node in selected.roots} == {
        "notebook", "team/notebook-editor",
    }
    assert selected.parent_of(compiled.index.find("team/notebook-editor")) is None
    notebook_principal = Principal(
        subject="notebook-hermes",
        claims={"contexture_select": ["notebook", "team/notebook-editor"]},
    )
    assert _principal_surface_ceiling(notebook_principal) == SurfaceSelection.only(
        ("notebook", "team/notebook-editor")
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
    print("Notebook Contexture surface: exactly Authority + deep editor profile PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
