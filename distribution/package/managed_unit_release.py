#!/usr/bin/env python3
"""Package one machine-side managed unit as an opaque, deterministic release.

Two managed units ship this way today — the Runner and the Activity probe — and
they share every part of the mechanism: a payload of files, a manifest of
digests, and a self-contained applier that installs them transactionally into a
directory on the target machine.

The applier is the reason this is shared rather than copied. It is the piece that
must never be half-updated: it refuses to overwrite files it does not own, backs
up what it replaces, rolls back the whole set on any failure, and removes files a
previous release owned but this one dropped. A second copy of that logic would
inevitably drift, and the drift would surface as a machine left in a half-applied
state — the exact failure the transaction exists to prevent.

What a managed unit supplies is only its identity, its file list and (optionally)
which shipped file seeds its first-run configuration. Nothing here knows what a
Runner or a probe is.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path


APPLIER = r'''#!/usr/bin/env python3
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(body): return "sha256:"+hashlib.sha256(body).hexdigest()
def present(path): return path.exists() or path.is_symlink()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--state",required=True);p.add_argument("--config",required=True);a=p.parse_args()
 root=Path(a.root).resolve();state=Path(a.state).resolve();config=Path(a.config).resolve();m=json.loads((HERE/"package.json").read_text())
 old=json.loads(state.read_text()) if state.is_file() else {};oldrows={x["path"]:x for x in old.get("owned_files",[])};owned=set(oldrows);desired={x["path"] for x in m["files"]}
 if old.get("release_digest")==m["release_digest"] and all((root/x["path"]).is_file() and sha((root/x["path"]).read_bytes())==x["digest"] for x in old.get("owned_files",[])): print("noop");return
 conflicts=[x["path"] for x in m["files"] if present(root/x["path"]) and x["path"] not in owned]
 if conflicts: raise SystemExit("refuse to overwrite unowned files: "+repr(conflicts))
 modified=[rel for rel,row in oldrows.items() if present(root/rel) and (not (root/rel).is_file() or (root/rel).is_symlink() or sha((root/rel).read_bytes())!=row["digest"])]
 if modified: raise SystemExit("refuse to overwrite modified owned files: "+repr(modified))
 state.parent.mkdir(parents=True,exist_ok=True);stage=Path(tempfile.mkdtemp(prefix="oc-runner-stage-",dir=str(state.parent)));backup=Path(tempfile.mkdtemp(prefix="oc-runner-backup-",dir=str(state.parent)));changed=[];created_config=bool(old.get("config_created"));config_digest=old.get("config_digest");seeded_config=False
 try:
  for x in m["files"]:
   src=HERE/"payload"/x["path"]
   if sha(src.read_bytes())!=x["digest"]: raise RuntimeError("payload digest mismatch: "+x["path"])
   dst=stage/x["path"];dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
  for x in m["files"]:
   dst=root/x["path"];bak=backup/x["path"]
   if dst.exists():bak.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,bak)
   dst.parent.mkdir(parents=True,exist_ok=True);os.replace(stage/x["path"],dst);changed.append(x["path"])
  for rel in owned-desired:
   path=root/rel
   if path.is_file():path.unlink()
  template=m.get("config_template")
  if template and not config.exists():
   config.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/template,config);created_config=True;seeded_config=True;config_digest=sha(config.read_bytes())
  result={"schema":"oc.installed-state/1","target":m["component"],"scope":"user","release_digest":m["release_digest"],"adapter_version":1,"profiles":[],"owned_files":m["files"],"mcp_servers":[],"applied_at":datetime.now(timezone.utc).isoformat(),"config":str(config),"config_created":created_config,"config_digest":config_digest}
  tmp=state.with_suffix(".tmp");tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n");os.replace(tmp,state);print("applied")
 except Exception:
  for rel in reversed(changed):
   dst=root/rel;bak=backup/rel
   if bak.exists():dst.parent.mkdir(parents=True,exist_ok=True);os.replace(bak,dst)
   elif dst.exists():dst.unlink()
  if seeded_config and config.is_file():config.unlink()
  raise
 finally:shutil.rmtree(stage,ignore_errors=True);shutil.rmtree(backup,ignore_errors=True)
main()
'''


def digest(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def collect(base: Path, roots) -> dict[str, bytes]:
    """Read a component's payload, keyed by its path relative to `base`.

    Compiled artefacts are skipped rather than filtered later: a `.pyc` in the
    payload would change the release digest on every machine that imported the
    source, making an unchanged component look like a new release.
    """
    files: dict[str, bytes] = {}
    for root in roots:
        paths = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in paths:
            if (not path.is_file() or "__pycache__" in path.parts
                    or path.suffix == ".pyc"):
                continue
            files[path.relative_to(base).as_posix()] = path.read_bytes()
    return files


def build(component: str, payload: dict[str, bytes], out: Path, *,
          authorization_default: str = "disabled",
          config_template: str | None = None,
          extra_payload: dict[str, bytes] | None = None) -> dict[str, object]:
    """Write `<component>.tar.gz` plus its manifest, and return the manifest.

    Deterministic on purpose: fixed mtimes, sorted members, no owner names. The
    release digest is the component's identity, and an installer decides whether
    it has work to do by comparing it — a digest that changed because a tar
    recorded today's date would make every machine reinstall on every build.
    """
    payload = dict(payload)
    payload.update(extra_payload or {})
    records = [{"path": path, "digest": digest(body),
                "owner": "component://%s" % component}
               for path, body in sorted(payload.items())]
    release_digest = digest(json.dumps(records, sort_keys=True,
                                       separators=(",", ":")).encode())
    package = {"schema": "oc.component-package/1", "component": component,
               "release_digest": release_digest, "files": records,
               "authorization_default": authorization_default,
               # Which shipped file seeds a first-run configuration, or null for a
               # component that needs none. Declared rather than assumed: the
               # applier is shared, and a hardcoded filename inside it would let
               # one component's convention silently decide another's install.
               "config_template": config_template}
    members = {"payload/%s" % path: body for path, body in payload.items()}
    members["package.json"] = (json.dumps(package, ensure_ascii=False, indent=2,
                                          sort_keys=True) + "\n").encode()
    members["apply.py"] = APPLIER.encode()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as archive:
        for name, body in sorted(members.items()):
            info = tarfile.TarInfo(name)
            info.size = len(body); info.mtime = 0; info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o755 if name == "apply.py" or name.endswith(".py") else 0o644
            archive.addfile(info, io.BytesIO(body))
    out.mkdir(parents=True, exist_ok=True)
    tar_path = out / ("%s.tar.gz" % component)
    with tar_path.open("wb") as stream:
        with gzip.GzipFile(fileobj=stream, mode="wb", filename="", mtime=0) as zipped:
            zipped.write(raw.getvalue())
    manifest = {"schema": "oc.component-release/1", "component": component,
                "version": release_digest, "tar": tar_path.name,
                "tar_digest": digest(tar_path.read_bytes())}
    (out / ("%s.manifest.json" % component)).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return manifest


__all__ = ["APPLIER", "build", "collect", "digest"]
