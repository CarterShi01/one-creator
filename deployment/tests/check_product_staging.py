"""Offline, repo-less validation of the complete selected Personal payload.

No Docker, network, Cython or provider data. Run with the normal test dependencies.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from deployment.product_sources import stage, select, policy
from ops import source_manager


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contexture-source", type=Path, required=True)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--receipts-directory", type=Path)
    parser.add_argument("--deployment-suite", action="store_true")
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    if args.audit:
        for kind in ("oc-app", "native"):
            receipt, files = select(ROOT, kind)
            print("SELECTION", kind, len(files), receipt["manifest_sha256"], flush=True)
        subprocess.run(["git", "--no-pager", "status", "--short", "--", "deployment", ".dockerignore", ".github", "tools/verification"], cwd=ROOT, check=True)
        subprocess.run(["git", "--no-pager", "rev-parse", "HEAD"], cwd=ROOT, check=True)
        subprocess.run(["git", "--no-pager", "diff", "--check", "--", "deployment", ".dockerignore", ".github", "tools/verification"], cwd=ROOT, check=True)
        return 0
    lock = next(x for x in source_manager.load_locks("core") if x.id == "contexture")
    with tempfile.TemporaryDirectory(prefix="deployment-product-") as temporary:
        # A local exact clone avoids copying adjacent WIP or changing its SSH remote.
        source = Path(temporary) / "contexture-source"
        subprocess.run(["git", "clone", "--no-hardlinks", "--no-checkout", str(args.contexture_source), str(source)], check=True)
        subprocess.run(["git", "-C", str(source), "checkout", "--detach", lock.commit], check=True)
        subprocess.run(["git", "-C", str(source), "remote", "set-url", "origin", lock.repository], check=True)
        clean = replace(lock, checkout=source)
        source_manager.validate_checkout(clean)
        source = source_manager.materialize(clean)
        print("CLEAN_CONTEXTURE", lock.commit, source, flush=True)
        print("CONTEXTURE_TYPES", sorted({p.suffix for p in (source / "contexture").rglob("*") if p.is_file()}), flush=True)
        # A disposable source workspace has no external runtime at all. Selection,
        # receipt generation and the real application probe must still work.
        workspace = Path(temporary) / "workspace-without-external"
        workspace.mkdir()
        external = workspace / "hermes"
        external.mkdir()
        (external / "__init__.py").write_text("raise AssertionError('external runtime imported')\n")
        shutil.rmtree(external)
        for kind in ("oc-app", "native"):
            for folder in policy()["required_roots"][kind]:
                (workspace / folder).mkdir(parents=True, exist_ok=True)
            for name, data in select(ROOT, kind)[1].items():
                target = workspace / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        assert not external.exists()
        destination = args.destination or Path(temporary) / "product"
        receipt = stage(workspace, "oc-app", destination, source / "contexture")
        assert not any(name.startswith("hermes/") for name in receipt["files"])
        print("NO_MOCK_SOURCE_WORKSPACE_HERMES_ZERO_PASS", flush=True)
        print("STAGED", len(receipt["files"]), destination, flush=True)
        for name in receipt["files"]:
            if name.endswith((".py", ".pyi")):
                compile((destination / name).read_bytes(), name, "exec")
        for name in ["storage/adapters/filesystem.py", "storage/files.py",
                     "oc_app/bootstrap/owner_import.py", "oc_app/modules/account/adapters/migration.py",
                     "oc_app/modules/schedule/adapters/migration.py",
                     "oc_app/modules/team/adapters/migration.py", "oc_app/modules/team/adapters/usage_migration.py",
                     "oc_app/modules/project/context_genres.yaml", "hands/adapters/agents.json",
                     "oc_app/runtime/graph-seed.runtime.json",
                     "storage/core/layout.yaml", "storage/core/layout.schema.json",
                     "docs/reference/team-sources/sources.yaml"]:
            assert name in receipt["files"], name
        sys.path.insert(0, str(ROOT / "tools/verification"))
        from product_artifact_gate import inspect_files
        def verify_payload(expected):
            files = {p.relative_to(destination).as_posix(): p.read_bytes()
                     for p in destination.rglob("*") if p.is_file()}
            inspect_files(files, expected_receipts=expected)
        verify_payload({"product-files-oc-app.json": receipt})
        print("COMPLETE_SELECTION_SYNTAX_DATA_AND_RECEIPTS_PASS", flush=True)
        print("NATIVE", list(select(ROOT, "native")[1]), flush=True)
        environment = dict(os.environ, PYTHONPATH=str(destination), PYTHONDONTWRITEBYTECODE="1")
        probe = Path(__file__).with_name("product_runtime_probe.py").read_text()
        result = subprocess.run([sys.executable, "-B", "-c", probe], cwd=temporary, env=environment)
        if result.returncode:
            return result.returncode
        native = Path(temporary) / "native"
        native_receipt = stage(workspace, "native", native)
        if args.receipts_directory:
            args.receipts_directory.mkdir(parents=True, exist_ok=True)
            (args.receipts_directory / "product.json").write_text(json.dumps({
                "product-files-oc-app.json": receipt,
                "product-files-native.json": native_receipt}, sort_keys=True) + "\n")
        # The bundle's product/ directory is exactly these two payloads together.
        shutil.copytree(native, destination, dirs_exist_ok=True)
        verify_payload({"product-files-oc-app.json": receipt,
                        "product-files-native.json": native_receipt})
        result = subprocess.run([sys.executable, "-B", "-c",
            "import deployment.native.control, deployment.native.server, deployment.native.release, "
            "deployment.native.lifecycle; print('NATIVE_RUNTIME_ENTRYPOINTS_PASS')"],
            cwd=temporary, env=environment)
        if result.returncode:
            return result.returncode
        if args.deployment_suite:
            for name in ("deployment.tests.test_native_runtime", "deployment.tests.test_native_release",
                         "deployment.tests.test_protect",
                         "tools.verification.test_product_artifact_gate"):
                print("RUN_DEPLOYMENT_SUITE", name, flush=True)
                result = subprocess.run([sys.executable, "-B", "-m", "unittest", name], cwd=ROOT,
                                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                if result.returncode:
                    return result.returncode
            print("ALL_LOCAL_DEPLOYMENT_CHECKS_PASS", flush=True)
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
