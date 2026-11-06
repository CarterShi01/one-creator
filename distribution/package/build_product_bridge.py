"""Build the owned, standard-library WSL bridge for the native OC facade."""

from __future__ import annotations

import argparse
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[2]
PUBLIC_JSON = frozenset({
    "hands/adapters/agents.json",
    "deployment/personal-runtime.json",
    "deployment/product-source-manifest.json",
    "deployment/personal/config.schema.json",
    "deployment/schemas/release.schema.json",
})
ENTRY = r'''
import hashlib, os, pathlib, shutil, stat, sys, zipfile
source=pathlib.Path(sys.argv[0]).resolve()
if zipfile.is_zipfile(source):
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    product=pathlib.Path.home()/".oc"/"product"
    product.mkdir(parents=True,mode=0o700,exist_ok=True)
    if product.is_symlink() or product.stat().st_mode & 0o077:
        raise SystemExit("Unsafe OC product directory")
    parent=product/"bridges"
    parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    if parent.is_symlink() or parent.stat().st_mode & 0o077:
        raise SystemExit("Unsafe OC bridge cache")
    root=parent/digest
    if not root.exists():
        stage=parent/("."+digest+"-"+str(os.getpid()))
        stage.mkdir(mode=0o700)
        try:
            with zipfile.ZipFile(source) as archive:
                entries=archive.infolist()
                if len(entries)>256 or sum(i.file_size for i in entries)>8*1024*1024:
                    raise ValueError("Bridge package limit")
                for item in entries:
                    relative=pathlib.PurePosixPath(item.filename)
                    if relative.is_absolute() or ".." in relative.parts or "\\" in item.filename or stat.S_ISLNK(item.external_attr>>16):
                        raise ValueError("Unsafe bridge path")
                    destination=stage.joinpath(*relative.parts)
                    destination.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
                    destination.write_bytes(archive.read(item))
                    destination.chmod(0o400)
            os.replace(stage,root)
        finally:
            if stage.exists(): shutil.rmtree(stage)
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise SystemExit("Unsafe OC bridge cache")
else:
    root=source.parent
sys.path.insert(0,str(root))
from distribution.client.product_rpc import main
raise SystemExit(main(bridge_root=root))
'''


def build(destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    sources = [ROOT / "desktop" / "__init__.py", ROOT / "desktop" / "runtime.py",
               ROOT / "desktop" / "bundle_check.py",
               ROOT / "distribution" / "__init__.py", ROOT / "hands" / "__init__.py"]
    for directory in ("distribution/client", "hands/adapters", "deployment"):
        sources.extend(path for path in (ROOT / directory).rglob("*")
                       if path.is_file()
                       and (path.suffix == ".py" or path.relative_to(ROOT).as_posix() in PUBLIC_JSON)
                       and "tests" not in path.relative_to(ROOT / directory).parts
                       and "__pycache__" not in path.parts)
    sources.extend([ROOT / "distribution" / "package" / "managed_unit_release.py"])
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("__main__.py", ENTRY)
        archive.writestr("bridge_main.py", ENTRY)
        archive.writestr("distribution/package/__init__.py", "")
        for path in sorted(set(sources)):
            archive.write(path, path.relative_to(ROOT).as_posix())
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", required=True, type=Path)
    build(parser.parse_args().destination)
