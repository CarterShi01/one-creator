"""Compile the staged product into the protected form a bundle ships.

A bundle must not carry the product's Python sources.  This stage replaces the
reviewed sources that :mod:`deployment.product_sources` staged with:

``product/_oc_native.so`` (``.pyd`` on Windows)
    One native library holding every natively compiled product module.  Each
    module is translated to C by Cython and compiled for the target platform;
    the library's own entry module (:mod:`deployment.native.native_loader`)
    resolves the product module names to the code inside it.

``<module>.pyc``
    The few modules that must stay interpreted ship as bytecode without
    source: those that define pydantic models, and those
    listed in the protection rules because a library they call insists on real
    Python function objects.  The share of such code is reported and bounded.

``product/product-protection.json``
    The receipt: for every source file its digest and how it shipped, the
    library digest, the toolchain and the coverage numbers.

The same command runs on any build machine for any target platform: the C
compiler is the pinned Zig toolchain, which cross-compiles to all five
platforms, and the target's Python headers come from the pinned CPython
archive the bundle already uses.

Build time is bounded by a content-addressed cache.  A module is translated
again only when its own source changed, and compiled again only when that C
changed or the target differs; a release that touches a handful of files
recompiles a handful of files and relinks.  Only a toolchain change
(``locks/protect.lock``) or a new Python pin rebuilds everything.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LOCKS = Path(__file__).resolve().parent / "locks"
LOADER_SOURCE = Path(__file__).with_name("native_loader.py")
SCHEMA = "contextoctopus.product-protection/1"
RECEIPT = "product-protection.json"
LIBRARY = "_oc_native"
#: Bump to discard every cached translation and object.
CACHE_EPOCH = 1
#: Cython keeps Python semantics: annotations are documentation, not C types.
DIRECTIVES = {"language_level": 3, "annotation_typing": False, "binding": True,
              "always_allow_keywords": True}
COMPILE_FLAGS = ("-Os", "-g0", "-w", "-fvisibility=hidden", "-DNDEBUG",
                 "-DCYTHON_CLINE_IN_TRACEBACK=0")
_TABLE_LINE = "_MODULES: dict = {}  # filled by deployment.native.protect\n"
_STUB = "import _oc_native\n_oc_native.adopt(__name__)\n"
_TRANSLATOR = r"""
import json, sys
from Cython.Compiler import Options
from Cython.Compiler.Main import CompilationOptions, compile as translate
Options.emit_code_comments = False
job = json.load(open(sys.argv[1], encoding="utf-8"))
failed = []
for item in job["modules"]:
    options = CompilationOptions(output_file=item["output"], compiler_directives=job["directives"],
                                 language_level=3)
    try:
        result = translate(item["source"], options, full_module_name=item["name"])
        if result.num_errors:
            failed.append(item["source"])
    except Exception as error:
        failed.append(f"{item['source']}: {error}")
json.dump(failed, open(sys.argv[2], "w", encoding="utf-8"))
"""


class ProtectionError(RuntimeError):
    """The product could not be protected; no partial product is acceptable."""


@dataclass(frozen=True, slots=True)
class Target:
    triple: str
    suffix: str
    #: Where the Python headers sit in the pinned CPython archive.
    include: str
    compile_flags: tuple[str, ...]
    link_flags: tuple[str, ...]


TARGETS = {
    "linux-x86_64": Target("x86_64-linux-gnu.2.17", ".so", "python/include/python3.12",
                           ("-fPIC",), ("-s",)),
    "linux-arm64": Target("aarch64-linux-gnu.2.17", ".so", "python/include/python3.12",
                          ("-fPIC",), ("-s",)),
    # The install name is fixed: by default it would record the build directory.
    "macos-arm64": Target("aarch64-macos.11.0", ".so", "python/include/python3.12", ("-fPIC",),
                          ("-Wl,-undefined,dynamic_lookup", "-Wl,-install_name,_oc_native.so")),
    "macos-x86_64": Target("x86_64-macos.10.15", ".so", "python/include/python3.12", ("-fPIC",),
                           ("-Wl,-undefined,dynamic_lookup", "-Wl,-install_name,_oc_native.so")),
    # CPython for Windows is an MSVC build; a C extension built for the GNU
    # ABI links against its import library and shares no C runtime objects.
    "windows-x86_64": Target("x86_64-windows-gnu", ".pyd", "python/include",
                             ("-DMS_WIN64",), ("-s", "-lpython312")),
}


@dataclass(slots=True)
class Module:
    root: int
    path: str
    name: str
    package: bool
    source: bytes
    tier: str = "native"
    reason: str = ""
    #: Digest of the reviewed source, before any build stamp.
    reviewed: str = ""

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.source).hexdigest()

    @property
    def symbol(self) -> str:
        return "m_" + hashlib.sha256(self.name.encode()).hexdigest()[:24]

    @property
    def init_name(self) -> str:
        """The identifier Cython gives this module's init function."""
        return "PyInit_" + self.name.rpartition(".")[2]

    @property
    def lines(self) -> int:
        return len(self.source.splitlines())


def _key(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rules() -> dict:
    sys.path.insert(0, str(REPO))
    from deployment.product_sources import policy

    rules = policy().get("protection")
    if not isinstance(rules, dict):
        raise ProtectionError("the product source manifest has no protection rules")
    return rules


def _matches(name: str, patterns) -> bool:
    from deployment.product_sources import matches

    return any(matches(name, pattern) for pattern in patterns)


def _module_imports(tree: ast.Module) -> set[str]:
    """Top-level names a module imports when it is loaded (not type-checking only)."""
    found: set[str] = set()

    def visit(statements) -> None:
        for node in statements:
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level:
                found.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.If):
                if "TYPE_CHECKING" not in ast.dump(node.test):
                    visit(node.body)
                visit(node.orelse)
            elif isinstance(node, ast.Try):
                visit(node.body)
                for handler in node.handlers:
                    visit(handler.body)
                visit(node.orelse)
                visit(node.finalbody)

    visit(tree.body)
    return found


def _stamp(relative: str, source: bytes, rules: dict, applied: set[str]) -> bytes:
    """Apply the build stamps: reviewed single-line constants a protected build flips."""
    for stamp in rules.get("stamps", ()):
        if stamp["path"] != relative:
            continue
        line = stamp["line"].encode()
        replacements = {
            line + b"\n": stamp["replacement"].encode() + b"\n",
            line + b"\r\n": stamp["replacement"].encode() + b"\r\n",
        }
        if (b"\n" in line or b"\r" in line
                or sum(source.count(candidate) for candidate in replacements) != 1):
            raise ProtectionError(f"build stamp does not match exactly one line of {relative}")
        for candidate, replacement in replacements.items():
            if candidate in source:
                source = source.replace(candidate, replacement)
                break
        applied.add(relative)
    return source


def collect(roots: list[Path], rules: dict) -> list[Module]:
    """Every Python module under the import roots, with its tier decided."""
    modules: dict[str, Module] = {}
    stamped: set[str] = set()
    for index, root in enumerate(roots):
        for path in sorted(root.rglob("*.py")):
            relative = path.relative_to(root).as_posix()
            parts = Path(relative).with_suffix("").parts
            package = parts[-1] == "__init__"
            name = ".".join(parts[:-1] if package else parts)
            if not name or not all(part.isidentifier() for part in name.split(".")):
                raise ProtectionError(f"not an importable module path: {relative}")
            if name in modules:
                raise ProtectionError(f"two sources define the module {name}")
            reviewed = path.read_bytes()
            module = Module(index, relative, name, package,
                            _stamp(relative, reviewed, rules, stamped) if index == 0 else reviewed,
                            reviewed=hashlib.sha256(reviewed).hexdigest())
            try:
                tree = ast.parse(module.source, filename=relative)
            except (SyntaxError, ValueError) as error:
                raise ProtectionError(f"invalid Python source: {relative}") from error
            inspected = sorted(_module_imports(tree) & set(rules["interpreted_import_roots"]))
            if _matches(relative, rules["interpreted"]):
                module.tier, module.reason = "interpreted", "listed in the protection rules"
            elif inspected:
                module.tier, module.reason = "interpreted", "imports " + ", ".join(inspected)
            if module.tier == "interpreted" and _matches(relative, rules["require_native"]):
                raise ProtectionError(f"{relative} must be native but {module.reason}")
            if module.tier == "interpreted" and "." not in name:
                raise ProtectionError(f"a top-level module must be native: {relative}")
            modules[name] = module
    if not modules:
        raise ProtectionError("no product modules to protect")
    missing = {stamp["path"] for stamp in rules.get("stamps", ())} - stamped
    if missing:
        raise ProtectionError("build stamp targets are missing: " + ", ".join(sorted(missing)))
    for name in stamped:
        if not _matches(name, rules["require_native"]):
            raise ProtectionError(f"a stamped module must be listed as require_native: {name}")
    return sorted(modules.values(), key=lambda module: module.name)


# --------------------------------------------------------------------------
# Toolchain


def toolchain(cache: Path, uv: str) -> dict:
    """Install the pinned Cython and Zig once per lock file; return their locations."""
    lock = LOCKS / "protect.lock"
    digest = _sha256(lock)
    home = cache / "toolchain" / digest[:16]
    marker = home / "ready.json"
    if not marker.is_file():
        shutil.rmtree(home, ignore_errors=True)
        site = home / "site"
        site.mkdir(parents=True)
        completed = subprocess.run(
            [uv, "pip", "install", "--target", str(site), "--python", sys.executable,
             "--only-binary", ":all:", "--require-hashes", "--no-deps", "-r", str(lock)],
            check=False)
        if completed.returncode != 0:
            raise ProtectionError("the pinned protection toolchain could not be installed")
        versions = {}
        for info in site.glob("*.dist-info"):
            name, _, version = info.name[:-len(".dist-info")].rpartition("-")
            versions[name.lower()] = version
        if {"cython", "ziglang"} - set(versions):
            raise ProtectionError("the protection lock must pin Cython and ziglang")
        marker.write_text(json.dumps({"lock_sha256": digest, **versions}, sort_keys=True),
                          encoding="utf-8")
    document = json.loads(marker.read_text(encoding="utf-8"))
    site = home / "site"
    zig = site / "ziglang" / ("zig.exe" if os.name == "nt" else "zig")
    if not zig.is_file():
        raise ProtectionError("the installed Zig toolchain has no compiler binary")
    return {"site": site, "zig": zig, "cython": document["cython"], "zig_version": document["ziglang"],
            "lock_sha256": digest, "zig_cache": cache / "zig"}


def headers(cache: Path, archive: Path, archive_sha256: str, target: Target) -> Path:
    """Extract the target's Python headers (and import library) from its CPython archive."""
    home = cache / "headers" / archive_sha256[:16]
    if not (home / "ready").is_file():
        shutil.rmtree(home, ignore_errors=True)
        home.mkdir(parents=True)
        prefixes = (target.include + "/", "python/libs/")
        with tarfile.open(archive) as bundle:
            for member in bundle.getmembers():
                if not member.isfile() or not member.name.startswith(prefixes):
                    continue
                if not member.name.endswith(".h") and member.name != "python/libs/python312.lib":
                    continue
                destination = (home / member.name).resolve()
                if home.resolve() not in destination.parents:
                    raise ProtectionError("the CPython archive has an unsafe member")
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.extractfile(member) as source, open(destination, "wb") as stream:
                    shutil.copyfileobj(source, stream)
        if not (home / target.include / "Python.h").is_file():
            raise ProtectionError("the CPython archive has no Python headers for this platform")
        (home / "ready").write_text("", encoding="utf-8")
    return home


def default_jobs() -> int:
    """Parallel compilers this machine can afford (each needs under 1 GiB)."""
    count = os.cpu_count() or 2
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                count = min(count, max(1, int(line.split()[1]) // (1024 * 1024)))
    except (OSError, ValueError):
        # No /proc (a macOS build machine): allow one compiler per 2 GiB of installed memory.
        try:
            installed = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
            count = min(count, max(1, installed // (2 * 1024 ** 3)))
        except (OSError, ValueError, AttributeError):
            pass
    return max(1, min(count, 16))


# --------------------------------------------------------------------------
# Translation and compilation


def _publish(partial: Path, final: Path) -> None:
    final.parent.mkdir(parents=True, exist_ok=True)
    os.replace(partial, final)


def translate(units: list[tuple[str, str, bytes, Path]], tools: dict, jobs: int) -> None:
    """Cython: ``(module name, source path, source, cached C file)`` for every miss."""
    if not units:
        return
    with tempfile.TemporaryDirectory(prefix="oc-protect-") as scratch_name:
        scratch = Path(scratch_name)
        tree = scratch / "src"
        batches: list[list[dict]] = [[] for _ in range(min(jobs, len(units)))]
        ordered = sorted(units, key=lambda unit: len(unit[2]), reverse=True)
        for index, (name, relative, source, output) in enumerate(ordered):
            target = tree / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source)
            batches[index % len(batches)].append(
                {"name": name, "source": relative, "output": str(scratch / f"{index}.c"),
                 "final": str(output)})
        worker = scratch / "translate.py"
        worker.write_text(_TRANSLATOR, encoding="utf-8")
        environment = {**os.environ, "PYTHONPATH": str(tools["site"]), "PYTHONDONTWRITEBYTECODE": "1"}
        processes = []
        for index, batch in enumerate(batches):
            job = scratch / f"job-{index}.json"
            job.write_text(json.dumps({"directives": DIRECTIVES, "modules": batch}), encoding="utf-8")
            # Relative source paths are what the library reports in tracebacks.
            processes.append((batch, scratch / f"failed-{index}.json", subprocess.Popen(
                [sys.executable, str(worker), str(job), str(scratch / f"failed-{index}.json")],
                cwd=tree, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)))
        failures: list[str] = []
        for batch, report, process in processes:
            _, errors = process.communicate()
            if process.returncode != 0 or not report.is_file():
                failures.append(errors.strip()[-2000:] or "the Cython translator crashed")
                continue
            failures.extend(json.loads(report.read_text(encoding="utf-8")))
            for item in batch:
                if Path(item["output"]).is_file():
                    _publish(Path(item["output"]), Path(item["final"]))
        if failures:
            raise ProtectionError("Cython could not translate:\n" + "\n".join(sorted(failures)))


def compile_objects(units: list[tuple[Path, Path, tuple[str, ...]]], tools: dict,
                    target: Target, include: Path, jobs: int) -> None:
    """Zig cc: ``(C file, cached object, extra flags)`` for every miss."""
    if not units:
        return
    environment = {**os.environ, "ZIG_GLOBAL_CACHE_DIR": str(tools["zig_cache"]),
                   "ZIG_LOCAL_CACHE_DIR": str(tools["zig_cache"])}
    base = [str(tools["zig"]), "cc", "-target", target.triple, "-c", *COMPILE_FLAGS,
            *target.compile_flags, "-I", str(include)]

    def one(unit: tuple[Path, Path, tuple[str, ...]]) -> str | None:
        source, output, extra = unit
        output.parent.mkdir(parents=True, exist_ok=True)
        partial = output.with_name(f"{output.name}.{os.getpid()}.partial")
        completed = subprocess.run([*base, *extra, str(source), "-o", str(partial)],
                                   env=environment, capture_output=True, text=True, check=False)
        if completed.returncode != 0 or not partial.is_file():
            partial.unlink(missing_ok=True)
            return f"{source.name}: {completed.stderr.strip()[-1500:]}"
        os.replace(partial, output)
        return None

    # The largest translation units first, so the pool never ends on one slow file.
    ordered = sorted(units, key=lambda unit: unit[0].stat().st_size, reverse=True)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        failures = [failure for failure in pool.map(one, ordered) if failure]
    if failures:
        raise ProtectionError("the C compiler failed:\n" + "\n".join(failures[:20]))


def link(objects: list[Path], output: Path, tools: dict, target: Target, include_home: Path) -> None:
    environment = {**os.environ, "ZIG_GLOBAL_CACHE_DIR": str(tools["zig_cache"]),
                   "ZIG_LOCAL_CACHE_DIR": str(tools["zig_cache"])}
    with tempfile.TemporaryDirectory(prefix="oc-link-") as scratch:
        # A response file: hundreds of objects exceed a Windows command line.
        response = Path(scratch) / "objects.rsp"
        response.write_text("\n".join(f'"{path.as_posix()}"' for path in objects), encoding="utf-8")
        partial = Path(scratch) / output.name
        command = [str(tools["zig"]), "cc", "-target", target.triple, "-shared", "-Os",
                   f"@{response}", *target.link_flags]
        if target.suffix == ".pyd":
            command += ["-L", str(include_home / "python" / "libs")]
        completed = subprocess.run([*command, "-o", str(partial)], env=environment,
                                   capture_output=True, text=True, check=False)
        if completed.returncode != 0 or not partial.is_file():
            raise ProtectionError("the native library could not be linked:\n"
                                  + completed.stderr.strip()[-3000:])
        shutil.copyfile(partial, output)
    os.chmod(output, 0o755)


def _bytecode(module: Module, destination: Path) -> None:
    """Sourceless bytecode whose recorded file name is the product-relative path."""
    with tempfile.TemporaryDirectory(prefix="oc-bytecode-") as scratch:
        source = Path(scratch) / "module.py"
        source.write_bytes(module.source)
        py_compile.compile(str(source), cfile=str(destination), dfile=module.path, doraise=True,
                           optimize=0, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)


# --------------------------------------------------------------------------
# The stage


def protect(product: Path, facade: Path | None, platform: str, *, python_archive: Path,
            python_sha256: str, cache: Path, uv: str, jobs: int | None = None,
            rules: dict | None = None) -> dict:
    """Replace the sources under ``product`` (and ``facade``) with their protected form.

    ``rules`` defaults to the ``protection`` section of the product source manifest.
    """
    if sys.version_info[:2] != (3, 12):
        raise ProtectionError("the protected product must be built with Python 3.12 "
                              "(the bytecode of interpreted modules is version-specific)")
    if platform not in TARGETS:
        raise ProtectionError(f"unsupported platform: {platform}")
    started = time.monotonic()
    target = TARGETS[platform]
    rules = _rules() if rules is None else rules
    cache = cache.resolve() / "protect"
    jobs = jobs or default_jobs()
    roots = [product] + ([facade] if facade is not None else [])
    modules = collect(roots, rules)
    native = [module for module in modules if module.tier == "native"]
    interpreted = [module for module in modules if module.tier == "interpreted"]
    total_lines = sum(module.lines for module in modules)
    share = sum(module.lines for module in interpreted) / max(1, total_lines)
    if share > float(rules["max_interpreted_line_share"]):
        raise ProtectionError(
            f"{share:.1%} of the product would ship as bytecode; the protection rules allow "
            f"{float(rules['max_interpreted_line_share']):.0%}")
    for top in sorted({module.name.split(".")[0] for module in modules}):
        if not any(module.name == top and module.package and module.tier == "native"
                   for module in modules):
            raise ProtectionError(f"top-level package {top} needs a native __init__")

    tools = toolchain(cache, uv)
    include_home = headers(cache, python_archive, python_sha256, target)
    table = {module.name: (module.symbol, module.package, module.path, module.root)
             for module in native}
    defined = {module.name for module in modules}
    for module in native:
        # A directory without ``__init__`` is a namespace package only while it
        # exists on disk; once its modules are in the library the table keeps it.
        parts = module.name.split(".")
        directory = Path(module.path).parent if not module.package else Path(module.path).parent.parent
        for depth in range(len(parts) - 1, 0, -1):
            parent = ".".join(parts[:depth])
            if parent not in defined and parent not in table:
                table[parent] = (None, True, (directory / "__init__.py").as_posix(), module.root)
            directory = directory.parent
    loader_source = LOADER_SOURCE.read_text(encoding="utf-8")
    if loader_source.count(_TABLE_LINE) != 1:
        raise ProtectionError("the native loader has no module table placeholder")
    loader = Module(0, LIBRARY + ".py", LIBRARY, False,
                    loader_source.replace(_TABLE_LINE, f"_MODULES: dict = {table!r}\n").encode())

    # Stage 1: Python -> C, shared by every platform.
    translations: dict[str, Path] = {}
    missing_c = []
    for module in [*native, loader]:
        key = _key(CACHE_EPOCH, tools["cython"], DIRECTIVES, module.name, module.package, module.digest)
        translations[module.name] = cache / "c" / key[:2] / f"{key}.c"
        if not translations[module.name].is_file():
            missing_c.append((module.name, module.path, module.source, translations[module.name]))
    translate(missing_c, tools, jobs)

    # Stage 2: C -> object for this platform.
    objects: dict[str, Path] = {}
    missing_o = []
    for module in [*native, loader]:
        rename = () if module is loader else (
            f"-D{module.init_name}=PyInit_{module.symbol}",
            # For a package Cython also defines PyInit___init__ on Windows.
            *((f"-DPyInit___init__=PyInit_{module.symbol}_package",) if module.package else ()))
        key = _key(CACHE_EPOCH, translations[module.name].name, tools["zig_version"], target.triple,
                   COMPILE_FLAGS, target.compile_flags, python_sha256, rename)
        objects[module.name] = cache / "o" / platform / key[:2] / f"{key}.o"
        if not objects[module.name].is_file():
            missing_o.append((translations[module.name], objects[module.name], rename))
    compile_objects(missing_o, tools, target, include_home / target.include, jobs)

    # Stage 3: one library, then swap the sources for it.
    library = product / (LIBRARY + target.suffix)
    link([objects[name] for name in sorted(objects)], library, tools, target, include_home)
    for module in modules:
        source = roots[module.root] / module.path
        if module.tier == "interpreted":
            _bytecode(module, source.with_suffix(".pyc"))
        elif module.package and "." not in module.name:
            stub = Module(module.root, module.path, module.name, True, _STUB.encode())
            _bytecode(stub, source.with_suffix(".pyc"))
        source.unlink()
    for root in roots:
        for cached in sorted(root.rglob("__pycache__"), reverse=True):
            shutil.rmtree(cached)
        for directory in sorted((path for path in root.rglob("*") if path.is_dir()), reverse=True):
            if not any(directory.iterdir()):
                directory.rmdir()
    source_suffixes = {".py", ".pyi", ".pyx", ".pxd", ".c", ".cc", ".cpp", ".cxx",
                       ".h", ".hpp", ".o", ".obj"}
    residue = [path.as_posix() for root in roots for path in root.rglob("*")
               if path.suffix.lower() in source_suffixes]
    if residue:
        raise ProtectionError("source remains in the protected product: " + ", ".join(residue[:5]))

    receipt = {
        "schema": SCHEMA,
        "platform": platform,
        "toolchain": {"cython": tools["cython"], "zig": tools["zig_version"],
                      "lock_sha256": tools["lock_sha256"], "python_archive_sha256": python_sha256},
        "library": {"file": library.name, "sha256": _sha256(library), "bytes": library.stat().st_size},
        "coverage": {
            "native_modules": len(native), "interpreted_modules": len(interpreted),
            "native_lines": total_lines - sum(module.lines for module in interpreted),
            "interpreted_lines": sum(module.lines for module in interpreted),
            "interpreted_line_share": round(share, 4),
        },
        "build": {"translated": len(missing_c), "compiled": len(missing_o),
                  "reused": len(objects) - len(missing_o), "jobs": jobs,
                  "seconds": round(time.monotonic() - started, 1)},
        "modules": {
            ("facade/" if module.root else "") + module.path: {
                "sha256": module.reviewed, "tier": module.tier,
                **({"reason": module.reason} if module.reason else {}),
            } for module in modules
        },
    }
    (product / RECEIPT).write_text(json.dumps(receipt, indent=1, sort_keys=True) + "\n",
                                   encoding="utf-8")
    return receipt


def smoke(bundle: Path, python: Path, imports: list[str]) -> dict:
    """Import the product's entry modules with the bundled interpreter.

    Run only when the bundle targets this machine.  It proves that the
    library loads and that the whole import graph behind every entry point
    initializes; it never starts a service.
    """
    script = (
        "import importlib, json, sys\n"
        "import _oc_native\n"
        "for name in sys.argv[1:]:\n"
        "    importlib.import_module(name)\n"
        "loaded = sum(1 for name in _oc_native._MODULES if name in sys.modules)\n"
        "print(json.dumps({'loaded': loaded, 'native': len(_oc_native._MODULES)}))\n"
    )
    from deployment.native.bundle import site_paths

    paths = [bundle / "facade", bundle / "product", *site_paths(bundle / "envs" / "core")]
    environment = {name: os.environ[name] for name in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "TMPDIR")
                   if name in os.environ}
    environment.update(PYTHONPATH=os.pathsep.join(str(path) for path in paths if path.is_dir()),
                       PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    completed = subprocess.run([str(python), "-s", "-c", script, *imports], cwd=bundle, env=environment,
                               capture_output=True, text=True, check=False, timeout=600)
    if completed.returncode != 0:
        raise ProtectionError("the protected product does not import:\n" + completed.stderr.strip()[-3000:])
    return json.loads(completed.stdout.strip().splitlines()[-1])


def verify_receipt(product: Path) -> dict:
    """Check that ``product`` is exactly what its protection receipt describes."""
    try:
        receipt = json.loads((product / RECEIPT).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProtectionError("the product has no protection receipt") from error
    library = receipt.get("library") if isinstance(receipt, dict) else None
    if receipt.get("schema") != SCHEMA or not isinstance(library, dict) \
            or not isinstance(receipt.get("modules"), dict):
        raise ProtectionError("the protection receipt is invalid")
    path = product / str(library.get("file"))
    if path.parent != product or not path.is_file() or _sha256(path) != library.get("sha256"):
        raise ProtectionError("the native library does not match the protection receipt")
    source_suffixes = {".py", ".pyi", ".pyx", ".pxd", ".c", ".cc", ".cpp", ".cxx",
                       ".h", ".hpp", ".o", ".obj"}
    for source in product.rglob("*"):
        if source.suffix.lower() in source_suffixes:
            raise ProtectionError(f"source in a protected product: {source.relative_to(product)}")
    return receipt


def activation_pin(public_key_pem: bytes) -> tuple[str, str]:
    """The ``_PINNED_ACTIVATION_KEYS`` entry of one official activation public key."""
    import base64

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    key = serialization.load_pem_public_key(public_key_pem)
    if not isinstance(key, Ed25519PublicKey):
        raise ProtectionError("the activation key must be an Ed25519 public key")
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(der).hexdigest()[:24], base64.b64encode(raw).decode("ascii")


def new_activation_key(directory: Path, name: str) -> tuple[str, str]:
    """Create an official activation signing key outside the repository.

    Writes ``<name>.pem`` (the private key), ``<name>.env`` (the same key as the
    official Home expects it, ``OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64``)
    and ``<name>.public.pem``; returns the entry to pin in the product.  The
    private files are owner-only and an existing key is never overwritten.
    """
    import base64

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    directory = directory.expanduser().resolve()
    if REPO in [directory, *directory.parents]:
        raise ProtectionError("the activation private key must live outside the repository")
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    private, environment, public = (directory / f"{name}{suffix}"
                                    for suffix in (".pem", ".env", ".public.pem"))
    if any(path.exists() for path in (private, environment, public)):
        raise ProtectionError(f"an activation key named {name} already exists in {directory}")
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    public_pem = key.public_key().public_bytes(serialization.Encoding.PEM,
                                               serialization.PublicFormat.SubjectPublicKeyInfo)
    for path, content in ((private, pem),
                          (environment, b"OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64="
                           + base64.b64encode(pem) + b"\n")):
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
    public.write_bytes(public_pem)
    return activation_pin(public_pem)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Protected product utilities.")
    commands = parser.add_subparsers(dest="command", required=True)
    pin = commands.add_parser(
        "pin", help="print the pinned-key entry for an official activation public key (PEM)")
    pin.add_argument("--public-key", type=Path, required=True)
    create = commands.add_parser(
        "new-activation-key",
        help="create an official activation signing key outside the repository and print its pin")
    create.add_argument("--directory", type=Path, required=True)
    create.add_argument("--name", default="activation-v1")
    verify = commands.add_parser("verify", help="check a bundle's product against its receipt")
    verify.add_argument("--product", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "pin":
            key_id, encoded = activation_pin(arguments.public_key.read_bytes())
            print(f'    "{key_id}": "{encoded}",')
        elif arguments.command == "new-activation-key":
            key_id, encoded = new_activation_key(arguments.directory, arguments.name)
            print(f'    "{key_id}": "{encoded}",')
        else:
            receipt = verify_receipt(arguments.product)
            print(json.dumps({"library": receipt["library"], "coverage": receipt["coverage"]},
                             sort_keys=True))
    except (ProtectionError, OSError, ValueError) as error:
        print(f"protection: {error}", file=sys.stderr)
        return 1
    return 0


__all__ = ["LIBRARY", "ProtectionError", "RECEIPT", "SCHEMA", "TARGETS", "activation_pin", "collect",
           "protect", "smoke", "verify_receipt"]


if __name__ == "__main__":
    sys.exit(main())
