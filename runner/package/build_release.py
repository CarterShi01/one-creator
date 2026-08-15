#!/usr/bin/env python3
"""Publish Runner as an opaque, deterministic component release.

Distribution transports this package but never imports Runner source or folds it
into the base Agent plugin. Installation remains separate from authorization:
the installer creates ``runner.yaml`` only when absent and its default is disabled.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1]
OUT = RUNNER / ".gen" / "release"

APPLIER = r'''#!/usr/bin/env python3
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(body): return "sha256:"+hashlib.sha256(body).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--state",required=True);p.add_argument("--config",required=True);a=p.parse_args()
 root=Path(a.root).resolve();state=Path(a.state).resolve();config=Path(a.config).resolve();m=json.loads((HERE/"package.json").read_text())
 old=json.loads(state.read_text()) if state.is_file() else {};owned={x["path"] for x in old.get("owned_files",[])};desired={x["path"] for x in m["files"]}
 if old.get("release_digest")==m["release_digest"] and all((root/x["path"]).is_file() and sha((root/x["path"]).read_bytes())==x["digest"] for x in old.get("owned_files",[])): print("noop");return
 conflicts=[x["path"] for x in m["files"] if (root/x["path"]).exists() and x["path"] not in owned]
 if conflicts: raise SystemExit("refuse to overwrite unowned files: "+repr(conflicts))
 state.parent.mkdir(parents=True,exist_ok=True);stage=Path(tempfile.mkdtemp(prefix="oc-runner-stage-",dir=str(state.parent)));backup=Path(tempfile.mkdtemp(prefix="oc-runner-backup-",dir=str(state.parent)));changed=[]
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
  created_config=False
  if not config.exists():
   config.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/"config"/"runner.default.yaml",config);created_config=True
  result={"schema":"oc.installed-state/1","target":"runner","scope":"user","release_digest":m["release_digest"],"adapter_version":1,"profiles":[],"owned_files":m["files"],"mcp_servers":[],"applied_at":datetime.now(timezone.utc).isoformat(),"config":str(config),"config_created":created_config}
  tmp=state.with_suffix(".tmp");tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n");os.replace(tmp,state);print("applied")
 except Exception:
  for rel in reversed(changed):
   dst=root/rel;bak=backup/rel
   if bak.exists():dst.parent.mkdir(parents=True,exist_ok=True);os.replace(bak,dst)
   elif dst.exists():dst.unlink()
  raise
 finally:shutil.rmtree(stage,ignore_errors=True);shutil.rmtree(backup,ignore_errors=True)
main()
'''


def digest(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def sources() -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    roots = (RUNNER / "oc_runner.py", RUNNER / "oc_runner", RUNNER / "service",
             RUNNER / "security", RUNNER / "config" / "runner.default.yaml")
    for root in roots:
        paths = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in paths:
            if (not path.is_file() or "__pycache__" in path.parts
                    or path.suffix == ".pyc"):
                continue
            files[path.relative_to(RUNNER).as_posix()] = path.read_bytes()
    return files


def build(out: Path = OUT) -> dict[str, object]:
    payload = sources()
    records = [{"path": path, "digest": digest(body), "owner": "component://runner"}
               for path, body in sorted(payload.items())]
    release_digest = digest(json.dumps(records, sort_keys=True,
                                       separators=(",", ":")).encode())
    package = {"schema": "oc.component-package/1", "component": "runner",
               "release_digest": release_digest, "files": records,
               "authorization_default": "disabled"}
    members = {f"payload/{path}": body for path, body in payload.items()}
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
    tar_path = out / "runner.tar.gz"
    with tar_path.open("wb") as stream:
        with gzip.GzipFile(fileobj=stream, mode="wb", filename="", mtime=0) as zipped:
            zipped.write(raw.getvalue())
    manifest = {"schema": "oc.component-release/1", "component": "runner",
                "version": release_digest, "tar": tar_path.name,
                "tar_digest": digest(tar_path.read_bytes())}
    (out / "runner.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return manifest


if __name__ == "__main__":
    result = build()
    print(f"✓ runner component: {result['version']}")
