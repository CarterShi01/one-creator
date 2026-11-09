"""Locate the application-bundled runtime (interpreters, environments, assets).

A packaged OC application ships one directory, ``runtime/``, described by a
``runtime.json`` manifest written by :mod:`deployment.native.build_bundle`::

    runtime/
      runtime.json
      python/                 relocatable CPython (python-build-standalone)
      envs/core/              site-packages for oc-app, Prefect and the worker
      envs/omnigent/          site-packages for the Omnigent server (mcp<2)
      product/                OC product sources (product_sources selector)
      web/                    OC Web Workspace build
      omnigent-web/           Omnigent Workbench build
      edge/caddy              HTTPS edge (Linux bundles; private-cloud placement only)

During development the same contract is satisfied by a checkout: the current
interpreter runs the core services and ``OC_NATIVE_OMNIGENT_PYTHON`` names an
interpreter whose environment has the locked Omnigent wheel installed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MANIFEST = "runtime.json"
MANIFEST_SCHEMA = "contextoctopus.native-bundle/1"
DEFAULT_OFFICIAL_HOME = "https://oc.enjoyapier.cloud"
_RELEASE_ID = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}")


class BundleError(RuntimeError):
    """The bundled runtime is incomplete or inconsistent."""


@dataclass(frozen=True, slots=True)
class RuntimeBundle:
    """Everything a native center needs to start, independent of the host."""

    release_id: str
    official_home: str
    python: Path
    core_paths: tuple[Path, ...]
    omnigent_python: Path
    omnigent_paths: tuple[Path, ...]
    web_root: Path | None
    omnigent_web_root: Path | None
    packaged: bool
    #: The bundled HTTPS edge; only a private-cloud placement starts it.
    edge_binary: Path | None = None

    def core_environment(self) -> dict[str, str]:
        return _python_environment(self.core_paths)

    def omnigent_environment(self) -> dict[str, str]:
        return _python_environment(self.omnigent_paths)


def site_paths(directory: Path) -> list[Path]:
    """``directory`` followed by the directories its ``.pth`` files add.

    The bundled environments are put on ``PYTHONPATH``, where Python does not
    read ``.pth`` files.  Most packages do not need one; pywin32 does — its
    modules (``pywintypes``, ``win32api``, …) live in subdirectories that only
    ``pywin32.pth`` names, and the MCP SDK imports them on Windows.
    """
    paths = [directory]
    try:
        files = sorted(directory.glob("*.pth"))
    except OSError:
        return paths
    for file in files:
        try:
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            # ``import …`` lines are code that only the site machinery runs.
            if not line or line.startswith("#") or line.split(None, 1)[0] == "import":
                continue
            candidate = directory / line.replace("\\", "/")
            if candidate.is_dir() and candidate not in paths:
                paths.append(candidate)
    return paths


def _python_environment(paths: tuple[Path, ...]) -> dict[str, str]:
    environment = {"PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
                   "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    if paths:
        environment["PYTHONPATH"] = os.pathsep.join(
            str(entry) for path in paths for entry in site_paths(path))
    return environment


def _interpreter(root: Path) -> Path:
    if os.name == "nt":
        return root / "python.exe"
    return root / "bin" / "python3"


def _directory(value: Path, label: str) -> Path:
    if not value.is_dir():
        raise BundleError(f"bundled {label} is missing")
    return value


def load_bundle(root: Path) -> RuntimeBundle:
    """Load and validate a packaged ``runtime/`` directory."""
    root = root.resolve()
    try:
        document = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BundleError("bundled runtime manifest is unreadable") from error
    if not isinstance(document, dict) or document.get("schema") != MANIFEST_SCHEMA:
        raise BundleError("bundled runtime manifest schema is invalid")
    release_id = document.get("release_id")
    official = document.get("official_home")
    if not isinstance(release_id, str) or not _RELEASE_ID.fullmatch(release_id):
        raise BundleError("bundled runtime release ID is invalid")
    if not isinstance(official, str) or not official.startswith("https://"):
        raise BundleError("bundled official Home origin is invalid")
    python = _interpreter(_directory(root / "python", "interpreter"))
    if not python.is_file():
        raise BundleError("bundled interpreter is missing")
    product = _directory(root / "product", "product sources")
    core = _directory(root / "envs" / "core", "core environment")
    omnigent = _directory(root / "envs" / "omnigent", "Omnigent environment")
    web = root / "web"
    omnigent_web = root / "omnigent-web"
    edge = root / "edge" / ("caddy.exe" if os.name == "nt" else "caddy")
    return RuntimeBundle(
        release_id=release_id,
        official_home=official.rstrip("/"),
        python=python,
        core_paths=(product, core),
        omnigent_python=python,
        omnigent_paths=(omnigent,),
        web_root=web if (web / "index.html").is_file() else None,
        omnigent_web_root=omnigent_web if (omnigent_web / "index.html").is_file() else None,
        packaged=True,
        edge_binary=edge if edge.is_file() else None,
    )


def _checkout_release_id(checkout: Path) -> str:
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=checkout, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        revision = ""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        revision = "0" * 40
    return f"0.0.0-dev-{revision[:12]}"


def development_bundle(checkout: Path | None = None) -> RuntimeBundle:
    """Describe a source checkout as a bundle (developer machines only)."""
    checkout = (checkout or Path(__file__).resolve().parents[2]).resolve()
    omnigent = os.environ.get("OC_NATIVE_OMNIGENT_PYTHON", "").strip()
    if not omnigent:
        raise BundleError(
            "OC_NATIVE_OMNIGENT_PYTHON must name an interpreter with the locked Omnigent wheel"
        )
    contexture = os.environ.get("OC_NATIVE_CONTEXTURE_SOURCE", "").strip()
    core_paths = [checkout]
    if contexture:
        core_paths.insert(0, Path(contexture).resolve())
    elif (checkout / "vendor" / "contexture").is_dir():
        core_paths.insert(0, checkout / "vendor" / "contexture")
    web = Path(os.environ.get("OC_NATIVE_WEB_ROOT", checkout / "frontend" / "web" / "dist"))
    omnigent_web = os.environ.get("OC_NATIVE_OMNIGENT_WEB_ROOT", "").strip()
    edge = os.environ.get("OC_NATIVE_EDGE_BINARY", "").strip()
    return RuntimeBundle(
        release_id=os.environ.get("OC_NATIVE_RELEASE_ID") or _checkout_release_id(checkout),
        official_home=os.environ.get("OC_NATIVE_OFFICIAL_HOME", DEFAULT_OFFICIAL_HOME).rstrip("/"),
        python=Path(sys.executable),
        core_paths=tuple(core_paths),
        omnigent_python=Path(omnigent),
        omnigent_paths=(),
        web_root=web if (web / "index.html").is_file() else None,
        omnigent_web_root=(Path(omnigent_web)
                           if omnigent_web and (Path(omnigent_web) / "index.html").is_file()
                           else None),
        packaged=False,
        edge_binary=Path(edge) if edge and Path(edge).is_file() else None,
    )


def resolve_bundle(explicit: Path | None = None) -> RuntimeBundle:
    """Return the packaged bundle when present, else the development checkout."""
    candidate = explicit
    if candidate is None and os.environ.get("OC_NATIVE_RUNTIME"):
        candidate = Path(os.environ["OC_NATIVE_RUNTIME"])
    if candidate is None:
        # A packaged facade runs from <runtime>/product/deployment/native.
        guess = Path(__file__).resolve().parents[3]
        if (guess / MANIFEST).is_file():
            candidate = guess
    if candidate is not None:
        return load_bundle(candidate)
    return development_bundle()


__all__ = [
    "BundleError", "DEFAULT_OFFICIAL_HOME", "MANIFEST", "MANIFEST_SCHEMA",
    "RuntimeBundle", "development_bundle", "load_bundle", "resolve_bundle", "site_paths",
]
