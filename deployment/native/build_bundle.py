"""Build the application-bundled native runtime (``runtime/``).

    python deployment/native/build_bundle.py \\
        --output frontend/client/host/build/runtime \\
        --platform windows-x86_64 \\
        --release-id 3.1.0-<12 hex of the source revision> \\
        [--web-dist frontend/web/dist] [--omnigent-web-dist <Workbench build>]

The result is everything a person's computer needs to run OC with no other
software installed: a relocatable CPython (python-build-standalone), the two
hash-locked dependency environments, the product (the ``oc-app`` and
``native`` payloads of ``product-source-manifest.json`` and the desktop
host-control facade) and the two web builds.  Dependencies are resolved for
the *target* platform (``uv pip install --python-platform``) with binary
wheels only, and the product is cross-compiled, so a Windows bundle can be
assembled on a Linux build machine.  The layout is described by
``runtime.json`` (:mod:`deployment.native.bundle`).

The product never ships as Python source: the reviewed sources are compiled
into one native library by :mod:`deployment.native.protect`, whose compile
cache (under ``--cache``) makes a rebuild cost only what changed.
``--source-product`` keeps the sources instead; such a bundle is for
development and is refused by every release path.
"""

from __future__ import annotations

import argparse
import compileall
import hashlib
import json
import os
import platform as host_platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LOCKS = Path(__file__).resolve().parent / "locks"
OMNIGENT_RELEASE = REPO / "distribution" / ".gen" / "releases" / "omnigent-runtime.tar.gz"
OMNIGENT_MANIFEST = REPO / "distribution" / ".gen" / "releases" / "omnigent-runtime.manifest.json"
PLATFORMS = {
    "windows-x86_64": "x86_64-pc-windows-msvc",
    "linux-x86_64": "x86_64-unknown-linux-gnu",
    "linux-arm64": "aarch64-unknown-linux-gnu",
    "macos-arm64": "aarch64-apple-darwin",
    "macos-x86_64": "x86_64-apple-darwin",
}
PYTHON_VERSION = "3.12"
#: Pure-Python projects that publish no wheel; building them is platform-neutral.
#: Windows on Arm is not a target: cryptography publishes no win-arm64 wheel, and
#: those devices run the x86_64 build under emulation.
SOURCE_BUILD_ALLOWED = ("http-ece",)
_RELEASE_ID = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}")


class BuildError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: list[str], **kwargs) -> None:
    print("+", " ".join(command[:8]), "..." if len(command) > 8 else "", flush=True)
    completed = subprocess.run(command, check=False, **kwargs)
    if completed.returncode != 0:
        raise BuildError(f"command failed ({completed.returncode}): {command[0]} {command[1:3]}")


def _safe_extract(archive: tarfile.TarFile, destination: Path) -> None:
    root = destination.resolve()
    for member in archive.getmembers():
        target = (destination / member.name).resolve()
        if target != root and root not in target.parents:
            raise BuildError(f"archive member escapes the destination: {member.name}")
        if member.issym() or member.islnk():
            link = (target.parent / member.linkname).resolve()
            if root not in link.parents and link != root:
                raise BuildError(f"archive link escapes the destination: {member.name}")
    archive.extractall(destination, filter="tar")


def pinned_python(platform: str, cache: Path) -> tuple[Path, str]:
    """Download (once) the pinned CPython archive for *platform* and verify it."""
    import urllib.request

    pins = json.loads((LOCKS / "python.json").read_text(encoding="utf-8"))
    entry = pins["archives"][platform]
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / entry["file"]
    if not target.is_file() or _sha256(target) != entry["sha256"]:
        partial = target.with_name(target.name + ".partial")
        print(f"+ download {entry['file']}", flush=True)
        with urllib.request.urlopen(pins["base_url"] + entry["file"], timeout=300) as response, \
                open(partial, "wb") as stream:
            shutil.copyfileobj(response, stream)
        os.replace(partial, target)
    if _sha256(target) != entry["sha256"]:
        raise BuildError("the downloaded CPython archive does not match its pinned digest")
    return target, entry["sha256"]


def _digest(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_edge(output: Path, platform: str, cache: Path, archive: Path | None) -> str | None:
    """Add the HTTPS edge (Caddy) to Linux bundles.

    Only a private-cloud placement starts it, and that placement exists on
    Linux servers; desktop bundles for other systems carry no edge.
    """
    import urllib.request

    pins = json.loads((LOCKS / "edge.json").read_text(encoding="utf-8"))
    entry = pins["archives"].get(platform)
    if entry is None:
        return None
    if archive is None:
        cache.mkdir(parents=True, exist_ok=True)
        archive = cache / entry["file"]
        if not archive.is_file() or _digest(archive, "sha512") != entry["sha512"]:
            partial = archive.with_name(archive.name + ".partial")
            print(f"+ download {entry['file']}", flush=True)
            with urllib.request.urlopen(pins["base_url"] + entry["file"], timeout=300) as response, \
                    open(partial, "wb") as stream:
                shutil.copyfileobj(response, stream)
            os.replace(partial, archive)
    if _digest(archive, "sha512") != entry["sha512"]:
        raise BuildError("the edge archive does not match its pinned digest")
    edge = output / "edge"
    edge.mkdir()
    with tarfile.open(archive) as bundle:
        for name in ("caddy", "LICENSE"):
            member = bundle.getmember(name)
            if not member.isfile():
                raise BuildError(f"unexpected edge archive member: {name}")
            with bundle.extractfile(member) as source, open(edge / name, "wb") as target:
                shutil.copyfileobj(source, target)
    os.chmod(edge / "caddy", 0o755)
    return f"{pins['name']} {pins['version']}"


def install_python(output: Path, archive: Path, expected_sha256: str) -> Path:
    if _sha256(archive) != expected_sha256.lower():
        raise BuildError("the CPython archive digest does not match --python-sha256")
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        with tarfile.open(archive) as bundle:
            _safe_extract(bundle, Path(scratch))
        extracted = Path(scratch) / "python"
        if not extracted.is_dir():
            raise BuildError("the CPython archive must be an install_only build (top-level python/)")
        os.replace(extracted, output / "python")
    python = output / "python"
    for unused in ("include", "share"):
        shutil.rmtree(python / unused, ignore_errors=True)
    return python


def install_environment(target: Path, lock: Path, platform: str, *, uv: str) -> None:
    _run([uv, "pip", "install", "--target", str(target),
          "--python-version", PYTHON_VERSION, "--python-platform", PLATFORMS[platform],
          "--only-binary", ":all:",
          *[argument for name in SOURCE_BUILD_ALLOWED for argument in ("--no-binary", name)],
          "--require-hashes", "--no-deps", "--no-compile", "-r", str(lock)])


def install_omnigent(target: Path, platform: str, *, uv: str) -> str:
    manifest = json.loads(OMNIGENT_MANIFEST.read_text(encoding="utf-8"))
    digest = "sha256:" + _sha256(OMNIGENT_RELEASE)
    if manifest.get("tar_digest") != digest:
        raise BuildError("the reviewed Omnigent runtime release does not match its manifest")
    install_environment(target, LOCKS / "omnigent.lock", platform, uv=uv)
    with tempfile.TemporaryDirectory() as scratch:
        with tarfile.open(OMNIGENT_RELEASE) as bundle:
            _safe_extract(bundle, Path(scratch))
        wheels = sorted((Path(scratch) / "payload").glob("omnigent-*.whl"))
        if len(wheels) != 1:
            raise BuildError("the Omnigent runtime release must contain exactly one wheel")
        _run([uv, "pip", "install", "--target", str(target),
              "--python-version", PYTHON_VERSION, "--python-platform", PLATFORMS[platform],
              "--no-deps", "--no-compile", str(wheels[0])])
    return digest


def stage_product(output: Path, contexture: Path) -> dict[str, str]:
    sys.path.insert(0, str(REPO))
    from deployment.product_sources import stage

    product = output / "product"
    receipts = {}
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        core = Path(scratch) / "core"
        native = Path(scratch) / "native"
        receipts["oc-app"] = stage(REPO, "oc-app", core, contexture)["manifest_sha256"]
        receipts["native"] = stage(REPO, "native", native)["manifest_sha256"]
        os.replace(core, product)
        for source in native.rglob("*"):
            if source.is_file():
                destination = product / source.relative_to(native)
                if destination.exists():
                    raise BuildError(f"payloads overlap: {destination.relative_to(product)}")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
    facade = output / "facade" / "desktop"
    facade.mkdir(parents=True)
    for name in ("__init__.py", "runtime.py"):
        shutil.copy2(REPO / "desktop" / name, facade / name)
    return receipts


def copy_web(source: Path | None, destination: Path, label: str) -> bool:
    if source is None:
        print(f"! {label} build not supplied; the bundle will run without it", flush=True)
        return False
    if not (source / "index.html").is_file():
        raise BuildError(f"{label} build must contain index.html: {source}")
    shutil.copytree(source, destination, symlinks=False)
    return True


def remove_source_maps(output: Path) -> int:
    """Remove source maps bundled by either OC or an upstream dependency.

    Runtime packages are customer-distributable artifacts.  Debug symbols can
    be retained separately by a future protected release pipeline, but they
    must not ride inside the downloadable runtime itself.
    """
    removed = 0
    for path in output.rglob("*"):
        if path.is_file() and path.suffix.lower() == ".map":
            path.unlink()
            removed += 1
    return removed


def make_runtime_readable(output: Path) -> None:
    """Make immutable bundle bytes traversable by a dedicated service user.

    The installed runtime is root-owned, while the supervisor intentionally
    runs without root.  Temporary staging directories can otherwise leave a
    selected source tree at mode 0700 even though every file inside is safe to
    read.  A runtime bundle contains no Instance data or secrets.
    """
    for path in (output, *output.rglob("*")):
        if path.is_symlink():
            continue
        mode = path.stat().st_mode & 0o777
        if path.is_dir():
            os.chmod(path, mode | 0o055)
        elif path.is_file():
            os.chmod(path, mode | 0o044)


def write_notices(output: Path) -> None:
    """Index the upstream notices that ship in place with each component."""
    lines = ["Third-party software bundled with OC.", "",
             "CPython: python/ (see its LICENSE file).", ""]
    if (output / "edge" / "LICENSE").is_file():
        lines += ["Caddy (HTTPS edge): edge/caddy, Apache-2.0 (edge/LICENSE).", ""]
    for environment in ("core", "omnigent"):
        lines.append(f"Python packages in envs/{environment} (license files inside each *.dist-info):")
        for info in sorted((output / "envs" / environment).glob("*.dist-info")):
            lines.append(f"  {info.name[:-len('.dist-info')]}")
        lines.append("")
    (output / "THIRD-PARTY-NOTICES.txt").write_text("\n".join(lines), encoding="utf-8")


def host_platform_name() -> str | None:
    """The bundle platform this build machine can run, if any."""
    machine = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "arm64", "arm64": "arm64"}.get(
        host_platform.machine().lower())
    system = {"linux": "linux", "darwin": "macos", "win32": "windows"}.get(sys.platform)
    name = f"{system}-{machine}"
    return name if name in PLATFORMS else None


def protect_product(output: Path, arguments: argparse.Namespace, archive: Path, cache: Path,
                    uv: str) -> dict:
    """Replace the staged sources with the native library; verify it when it can run here."""
    sys.path.insert(0, str(REPO))
    from deployment.native import protect
    from deployment.product_sources import policy

    try:
        receipt = protect.protect(
            output / "product", output / "facade", arguments.platform, python_archive=archive,
            python_sha256=arguments.python_sha256.lower(), cache=cache, uv=uv, jobs=arguments.jobs)
        summary = {"schema": receipt["schema"], "library": receipt["library"],
                   "coverage": receipt["coverage"], "toolchain": receipt["toolchain"],
                   "build": receipt["build"], "verified": None}
        if arguments.platform == host_platform_name():
            interpreter = output / "python" / ("python.exe" if os.name == "nt" else "bin/python3")
            summary["verified"] = protect.smoke(
                output, interpreter, list(policy()["protection"]["smoke_imports"]))
        else:
            print(f"! {arguments.platform} cannot run on this machine; the protected product "
                  "was built but not imported", flush=True)
    except protect.ProtectionError as error:
        raise BuildError(str(error)) from error
    build = summary["build"]
    print(f"+ protected product: {summary['coverage']['native_modules']} native modules, "
          f"{summary['coverage']['interpreted_line_share']:.1%} of lines as bytecode; "
          f"compiled {build['compiled']}, reused {build['reused']} in {build['seconds']}s", flush=True)
    return summary


def precompile(output: Path, *, product: bool) -> None:
    """Ship bytecode so a first start does not compile the whole closure."""
    if sys.version_info[:2] != (3, 12):
        print("! host Python is not 3.12; skipping bytecode precompilation", flush=True)
        return
    # A protected product has no Python source left to compile.
    for tree in (("product", "facade") if product else ()) + ("envs/core", "envs/omnigent"):
        # One worker: a process pool was killed for memory on small build machines.
        compileall.compile_dir(str(output / tree), quiet=1, workers=1,
                               invalidation_mode=compileall.py_compile.PycInvalidationMode.UNCHECKED_HASH)


def build(arguments: argparse.Namespace) -> dict:
    if not _RELEASE_ID.fullmatch(arguments.release_id):
        raise BuildError("--release-id must look like 3.1.0-<12 hex>")
    if not arguments.official_home.startswith("https://"):
        raise BuildError("--official-home must be HTTPS")
    output = arguments.output.resolve()
    if output.exists():
        if not arguments.replace:
            raise BuildError(f"{output} exists; pass --replace to rebuild it")
        shutil.rmtree(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir()
    uv = arguments.uv or shutil.which("uv")
    if not uv:
        raise BuildError("uv is required to assemble the dependency environments")
    contexture = (arguments.contexture_source or REPO / "vendor" / "contexture" / "contexture").resolve()
    cache = (arguments.cache or REPO / ".gen" / "native-cache").resolve()
    if arguments.python_archive is None:
        archive, digest = pinned_python(arguments.platform, cache)
    else:
        if not arguments.python_sha256:
            raise BuildError("--python-sha256 is required with --python-archive")
        archive, digest = arguments.python_archive.resolve(), arguments.python_sha256
    arguments.python_sha256 = digest
    install_python(partial, archive, digest)
    edge = install_edge(partial, arguments.platform, cache, arguments.edge_archive)
    install_environment(partial / "envs" / "core", LOCKS / "core.lock", arguments.platform, uv=uv)
    omnigent_digest = install_omnigent(partial / "envs" / "omnigent", arguments.platform, uv=uv)
    receipts = stage_product(partial, contexture)
    has_web = copy_web(arguments.web_dist, partial / "web", "Web Workspace")
    has_workbench = copy_web(arguments.omnigent_web_dist, partial / "omnigent-web", "Workbench")
    removed_source_maps = remove_source_maps(partial)
    if removed_source_maps:
        print(f"+ removed {removed_source_maps} distributable source maps", flush=True)
    write_notices(partial)
    protection = None
    if arguments.source_product:
        print("! --source-product: this bundle ships Python sources and cannot be released",
              flush=True)
    else:
        protection = protect_product(partial, arguments, archive, cache, uv)
    if not arguments.no_compile:
        precompile(partial, product=protection is None)
    manifest = {
        "schema": "contextoctopus.native-bundle/1",
        "release_id": arguments.release_id,
        "official_home": arguments.official_home.rstrip("/"),
        "platform": arguments.platform,
        "python_version": PYTHON_VERSION,
        "python_archive_sha256": arguments.python_sha256.lower(),
        "core_lock_sha256": _sha256(LOCKS / "core.lock"),
        "omnigent_lock_sha256": _sha256(LOCKS / "omnigent.lock"),
        "omnigent_release": omnigent_digest,
        "product_manifests": receipts,
        "protection": protection,
        "web": has_web,
        "workbench": has_workbench,
        "edge": edge,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (partial / "runtime.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                          encoding="utf-8")
    make_runtime_readable(partial)
    os.replace(partial, output)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--platform", choices=sorted(PLATFORMS), required=True)
    parser.add_argument("--python-archive", type=Path,
                        help="local install_only CPython archive (default: the pinned download)")
    parser.add_argument("--python-sha256")
    parser.add_argument("--cache", type=Path, help="download cache (default: .gen/native-cache)")
    parser.add_argument("--edge-archive", type=Path,
                        help="local Caddy release archive for a Linux bundle (default: the pinned download)")
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--official-home", default="https://oc.enjoyapier.cloud")
    parser.add_argument("--web-dist", type=Path)
    parser.add_argument("--omnigent-web-dist", type=Path)
    parser.add_argument("--contexture-source", type=Path)
    parser.add_argument("--uv")
    parser.add_argument("--no-compile", action="store_true")
    parser.add_argument("--source-product", action="store_true",
                        help="development only: ship the product as Python source (unreleasable)")
    parser.add_argument("--jobs", type=int, help="parallel compilers (default: by CPUs and memory)")
    parser.add_argument("--replace", action="store_true")
    arguments = parser.parse_args(argv)
    try:
        manifest = build(arguments)
    except BuildError as error:
        print(f"bundle build failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
