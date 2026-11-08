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
    installer_dockerfile = (ROOT / "deployment/personal/installer.Dockerfile").read_text()
    release_builder = (ROOT / "deployment/release-host/build-official-release.sh").read_text()
    assert "WORKDIR /opt/contextoctopus-installer" in installer_dockerfile
    assert 'ENTRYPOINT ["python", "-B", "/opt/contextoctopus-installer/deployment/contextoctopus.py"]' in installer_dockerfile
    assert "dst=/opt/contextoctopus" in release_builder and '"$installer_image" --help' in release_builder
    if args.audit:
        for kind in ("oc-app", "installer"):
            receipt, files = select(ROOT, kind)
            print("SELECTION", kind, len(files), receipt["manifest_sha256"], flush=True)
        for folder in ["deployment/providers", "ops/recovery"]:
            print("OVERLAY_NON_PYTHON", folder, [p.relative_to(ROOT).as_posix()
                  for p in (ROOT / folder).rglob("*") if p.is_file()
                  and p.suffix != ".py" and "__pycache__" not in p.parts], flush=True)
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
        for kind in ("oc-app", "installer"):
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
        print("INSTALLER", list(select(ROOT, "installer")[1]), flush=True)
        environment = dict(os.environ, PYTHONPATH=str(destination), PYTHONDONTWRITEBYTECODE="1")
        probe = Path(__file__).with_name("product_runtime_probe.py").read_text()
        result = subprocess.run([sys.executable, "-B", "-c", probe], cwd=temporary, env=environment)
        if result.returncode:
            return result.returncode
        installer = Path(temporary) / "installer"
        installer_receipt = stage(workspace, "installer", installer)
        if args.receipts_directory:
            args.receipts_directory.mkdir(parents=True, exist_ok=True)
            app_receipt = {"product-files-oc-app.json": receipt}
            (args.receipts_directory / "oc-app.json").write_text(json.dumps(app_receipt, sort_keys=True) + "\n")
            (args.receipts_directory / "installer.json").write_text(json.dumps({
                **app_receipt, "product-files-installer.json": installer_receipt}, sort_keys=True) + "\n")
        shutil.copytree(installer, destination, dirs_exist_ok=True)
        verify_payload({"product-files-oc-app.json": receipt,
                "product-files-installer.json": installer_receipt})
        result = subprocess.run([sys.executable, "-B", "-c",
            "import deployment.contextoctopus, ops.recovery.cli; print('INSTALLER_INHERITED_ENTRYPOINTS_PASS')"],
            cwd=temporary, env=environment)
        if result.returncode:
            return result.returncode
        if args.deployment_suite:
            tests = [
                "deployment/tests/selftest_deployment.py",
                "deployment/tests/selftest_digitalocean_ingress.py",
                "deployment/tests/selftest_digitalocean_first_login.py",
                "deployment/tests/selftest_personal_owner_bootstrap.py",
                "deployment/tests/selftest_personal_restore_candidate.py",
                "deployment/tests/selftest_restore_cutover.py",
                "deployment/tests/selftest_release_host.py",
                "deployment/tests/selftest_public_oci.py",
                "deployment/marketplace/digitalocean/verify_contract.py",
                "tools/verification/test_product_artifact_gate.py",
                "deployment/personal_image.py",
            ]
            for name in tests:
                print("RUN_DEPLOYMENT_SUITE", name, flush=True)
                result = subprocess.run([sys.executable, "-B", "-u", str(ROOT / name)], cwd=ROOT, env=environment)
                if result.returncode:
                    return result.returncode
            for command in [
                ["bash", "-n", "deployment/marketplace/digitalocean/scripts/verify-packer-template.sh"],
                [sys.executable, "-B", "tools/verification/product_source_boundary.py"],
                [sys.executable, "-B", "tools/verification/product_artifact_gate.py", "--source"],
                ["git", "--no-pager", "diff", "--check", "--", "deployment", ".dockerignore", ".github", "tools/verification"],
            ]:
                print("RUN_FINAL_GATE", command, flush=True)
                result = subprocess.run(command, cwd=ROOT, env=environment)
                if result.returncode:
                    return result.returncode
            print("ALL_LOCAL_DEPLOYMENT_CHECKS_PASS", flush=True)
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
