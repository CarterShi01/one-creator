#!/usr/bin/env python3
"""Compile two releases into deterministic, repo-less target packages."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
import tarfile
import tempfile
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
for path in (DIST, DIST / "model", DIST / "resolve", DIST / "plan",
             DIST / "render", DIST / "targets"):
    if str(path) not in sys.path: sys.path.insert(0, str(path))

import loader as target_loader  # noqa:E402
from planner import plan as compile_plan  # noqa:E402
from release_resolver import bootstrap_source, resolve  # noqa:E402
from renderer import TARGET_HAND, render  # noqa:E402


def build(target: str, out: Path, mcp_manifest: Path, *, profile: str = "runtime"):
    servers, digest, source_manifest = resolve(mcp_manifest, TARGET_HAND[target], profile=profile)
    source = bootstrap_source(source_manifest, profile)
    plan = compile_plan(target, servers, digest)
    tree = render(plan, target)
    applier = DIST / "apply" / "package_applier.py"
    applier_body = applier.read_bytes()
    migration = (DIST / "apply" / "claude_code_v1_migration.py") if target == "claude-code" else None
    migration_body = migration.read_bytes() if migration else b""
    remover_body = (DIST / "apply" / "uninstall.py").read_bytes()
    # Removal ships with the install: a machine that can be joined offline must
    # be leavable offline, so the runtime-path declaration and the remover both
    # travel inside the package rather than living only in the repo.
    uninstall = target_loader.load(target).get("uninstall")
    if uninstall is None:
        uninstall = {}
    if not isinstance(uninstall, dict):
        raise TypeError("target uninstall declaration must be an object")
    runtime_paths = list(target_loader.validate_uninstall(target, uninstall))
    package_release = _sha(json.dumps({
        "schema": "oc.distribution-release/2",
        "installation_plan": plan.release_digest,
        "rendered_tree": tree.release_digest,
        "adapter_digest": _sha(applier_body + migration_body + remover_body),
        "adapter_version": 2,
        "runtime_paths": runtime_paths,
        "bootstrap_source": source,
    }, sort_keys=True, separators=(",", ":")).encode())
    files = {f"payload/{item.path}": item.body for item in tree.files}
    payload_modes = {f"payload/{item.path}": item.mode for item in tree.files}
    package = {"schema": "oc.distribution-package/2", "target": target,
               "release_digest": package_release,
               "installation_plan_digest": plan.release_digest,
               "rendered_tree_digest": tree.release_digest,
               "adapter_digest": _sha(applier_body + migration_body + remover_body), "adapter_version": 2,
               "runtime_paths": runtime_paths,
               "bootstrap_source": source,
               "profiles": list(plan.profiles),
               "entrypoints": list(plan.entrypoints),
               "files": [{"path": item.path, "digest": _sha(item.body), "owner": item.owner,
                          "mode": item.mode}
                         for item in tree.files],
               "mcp_servers": [s["ref"] for s in plan.mcp_registrations],
               "degradations": list(plan.degradations)}
    files["package.json"] = (json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True)+"\n").encode()
    files["apply.py"] = applier_body
    files["uninstall.py"] = remover_body
    if migration:
        files["migrate-v1.py"] = migration_body
    out.mkdir(parents=True, exist_ok=True)
    stem = target if profile == "runtime" else f"{target}-{profile}"
    tar_path = out / f"{stem}.tar.gz"
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, body in sorted(files.items()):
            info=tarfile.TarInfo(name);info.size=len(body);info.mtime=0;info.uid=info.gid=0
            info.uname=info.gname=""
            info.mode = (0o755 if name in {"apply.py", "migrate-v1.py", "uninstall.py"}
                         else payload_modes.get(name, 0o644))
            tar.addfile(info,io.BytesIO(body))
    with tar_path.open("wb") as fp:
        with gzip.GzipFile(fileobj=fp, mode="wb", filename="", mtime=0) as gz: gz.write(raw.getvalue())
    manifest={"schema":"oc.bundle/2","target":target,"version":package_release,"files":len(files),
              "installation_plan_digest":plan.release_digest,"bootstrap_source":source,
              "tar":tar_path.name,"tar_digest":_sha(tar_path.read_bytes())}
    (out/f"{stem}.manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    return manifest


def _sha(body): return "sha256:"+hashlib.sha256(body).hexdigest()


def check(targets: list[str], out: Path, mcp_manifest: Path, *, profile: str) -> bool:
    with tempfile.TemporaryDirectory(prefix=f"oc-{profile}-release-check-") as directory:
        expected = Path(directory)
        for target in targets:
            build(target, expected, mcp_manifest, profile=profile)
        for target in targets:
            stem = target if profile == "runtime" else f"{target}-{profile}"
            for suffix in ("tar.gz", "manifest.json"):
                name = f"{stem}.{suffix}"
                if not (out / name).is_file():
                    return False
                if (out / name).read_bytes() != (expected / name).read_bytes():
                    return False
        return True


def main():
    p=argparse.ArgumentParser();p.add_argument("--target",choices=sorted(TARGET_HAND));p.add_argument("--profile",choices=("runtime","architecture"),default="runtime");p.add_argument("--out",default=str(DIST/".gen"/"releases"));p.add_argument("--check",action="store_true");a=p.parse_args()
    targets=[a.target] if a.target else sorted(target_loader.all_targets())
    if a.check:
        if not check(targets,Path(a.out),REPO/".gen"/"oc-app-capability-manifest.v2.json",profile=a.profile):
            raise SystemExit(
                f"OC {a.profile} Hand releases are stale; run "
                f"distribution/package/build_release.py --profile {a.profile}"
            )
        print(f"✓ OC {a.profile} Hand releases are fresh ({len(targets)} targets)")
        return
    for target in targets:
        result=build(target,Path(a.out),REPO/".gen"/"oc-app-capability-manifest.v2.json",profile=a.profile)
        print(f"✓ {target}: {result['version']} ({result['files']} files)")

if __name__=="__main__": main()
