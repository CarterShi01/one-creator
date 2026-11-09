"""Check that a bundle's native product library can be loaded by its interpreter.

    python deployment/tests/check_native_linkage.py --bundle <bundle> [--bundle <bundle> ...]

A library built for another operating system cannot be run on the build
machine, but whether the dynamic loader of that system will accept it is a
static fact, and this reads it from the files (needs the ``lief`` package):

* the library is built for the bundle's platform and exports one init
  function per native module of the protection receipt;
* every symbol it takes from Python exists in the Python runtime that ships
  in the same bundle — an unresolved import is how a load fails;
* it depends on nothing but that runtime and the system C library
  (Windows: the Universal CRT; Linux: glibc no newer than 2.17);
* a macOS arm64 library is code-signed (the system refuses unsigned code).

This does not replace running the bundle on the real system; it removes the
failure that would otherwise only show up there.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WINDOWS_SYSTEM = re.compile(r"(kernel32|api-ms-win-crt-[a-z0-9-]+)\.dll", re.I)
LINUX_SYSTEM = {"libc.so.6", "libm.so.6", "libpthread.so.0", "libdl.so.2"}


class LinkageError(RuntimeError):
    pass


def _lief():
    try:
        import lief
    except ImportError as error:
        raise LinkageError("this check needs the `lief` package (pip install lief)") from error
    lief.logging.disable()
    return lief


def _expected_modules(bundle: Path) -> tuple[str, int]:
    manifest = json.loads((bundle / "runtime.json").read_text(encoding="utf-8"))
    receipt = json.loads((bundle / "product" / "product-protection.json").read_text(encoding="utf-8"))
    native = sum(1 for entry in receipt["modules"].values() if entry["tier"] == "native")
    return manifest["platform"], native + 1  # plus the library's own entry module


def _glibc(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.removeprefix("GLIBC_").split("."))


def check(bundle: Path) -> dict:
    lief = _lief()
    platform, expected = _expected_modules(bundle)
    product = bundle / "product"
    problems: list[str] = []

    if platform.startswith("windows"):
        library = lief.PE.parse(str(product / "_oc_native.pyd"))
        runtime = lief.PE.parse(str(bundle / "python" / "python312.dll"))
        if library is None or runtime is None:
            raise LinkageError("the Windows library or python312.dll is unreadable")
        if library.header.machine != lief.PE.Header.MACHINE_TYPES.AMD64:
            problems.append("the library is not an x86_64 PE file")
        available = {entry.name for entry in runtime.get_export().entries}
        from_python = 0
        dependencies = []
        for imported in library.imports:
            dependencies.append(imported.name)
            if imported.name.lower() == "python312.dll":
                names = {entry.name for entry in imported.entries if entry.name}
                from_python = len(names)
                problems += [f"python312.dll does not export {name}" for name in sorted(names - available)]
            elif not WINDOWS_SYSTEM.fullmatch(imported.name):
                problems.append(f"unexpected dependency: {imported.name}")
        inits = {entry.name for entry in library.get_export().entries if entry.name.startswith("PyInit_")}
        # Each package also exports a Windows-only alias of its init function.
        inits = {name for name in inits if not name.endswith("_package")}
    elif platform.startswith("macos"):
        fat = lief.MachO.parse(str(product / "_oc_native.so"))
        library = fat.at(0) if fat is not None else None
        if library is None:
            raise LinkageError("the macOS library is unreadable")
        wanted = lief.MachO.Header.CPU_TYPE.ARM64 if platform.endswith("arm64") \
            else lief.MachO.Header.CPU_TYPE.X86_64
        if library.header.cpu_type != wanted:
            problems.append("the library is built for another CPU")
        available = set()
        for candidate in (bundle / "python" / "lib" / "libpython3.12.dylib",
                          bundle / "python" / "bin" / "python3.12"):
            parsed = lief.MachO.parse(str(candidate)) if candidate.is_file() else None
            if parsed is not None:
                available |= {symbol.name for symbol in parsed.at(0).exported_symbols}
        undefined = {symbol.name for symbol in library.imported_symbols}
        python_names = {name for name in undefined if re.match(r"_+Py", name)}
        from_python = len(python_names)
        problems += [f"the Python runtime does not export {name}" for name in sorted(python_names - available)]
        identity = [entry.name for entry in library.libraries
                    if entry.command == lief.MachO.LoadCommand.TYPE.ID_DYLIB]
        if identity != ["_oc_native.so"]:
            problems.append(f"the install name records a build path: {identity}")
        dependencies = [entry.name for entry in library.libraries
                        if entry.command != lief.MachO.LoadCommand.TYPE.ID_DYLIB]
        problems += [f"unexpected dependency: {name}" for name in dependencies
                     if not name.startswith("/usr/lib/libSystem")]
        if platform.endswith("arm64") and not library.has_code_signature:
            problems.append("the arm64 library carries no code signature")
        inits = {symbol.name.lstrip("_") for symbol in library.exported_symbols
                 if symbol.name.startswith("_PyInit_")}
        inits = {"PyInit_" + name.removeprefix("PyInit_") for name in inits}
    else:
        library = lief.ELF.parse(str(product / "_oc_native.so"))
        runtime = lief.ELF.parse(str(next(iter(sorted((bundle / "python" / "bin").glob("python3.1[0-9]"))))))
        if library is None or runtime is None:
            raise LinkageError("the Linux library or interpreter is unreadable")
        wanted = lief.ELF.ARCH.AARCH64 if platform.endswith("arm64") else lief.ELF.ARCH.X86_64
        if library.header.machine_type != wanted:
            problems.append("the library is built for another CPU")
        available = {symbol.name for symbol in runtime.exported_symbols}
        undefined = {symbol.name for symbol in library.dynamic_symbols
                     if symbol.shndx == 0 and symbol.name}
        python_names = {name for name in undefined if re.match(r"_?Py", name)}
        from_python = len(python_names)
        problems += [f"the interpreter does not export {name}" for name in sorted(python_names - available)]
        dependencies = [str(name) for name in library.libraries]
        problems += [f"unexpected dependency: {name}" for name in dependencies if name not in LINUX_SYSTEM]
        newest = max((_glibc(auxiliary.name) for requirement in library.symbols_version_requirement
                      for auxiliary in requirement.get_auxiliary_symbols()
                      if auxiliary.name.startswith("GLIBC_")), default=(0,))
        if newest > (2, 17):
            problems.append(f"needs glibc {'.'.join(map(str, newest))}, newer than the supported 2.17")
        inits = {symbol.name for symbol in library.exported_symbols if symbol.name.startswith("PyInit_")}

    if len(inits) != expected:
        problems.append(f"{len(inits)} init functions exported, the receipt has {expected} native modules")
    if not from_python:
        problems.append("the library takes no symbol from Python")
    if problems:
        raise LinkageError(f"{platform}: " + "; ".join(problems[:12]))
    return {"platform": platform, "init_functions": len(inits), "python_symbols": from_python,
            "dependencies": sorted(set(dependencies))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bundle", type=Path, action="append", required=True)
    arguments = parser.parse_args()
    failed = False
    for bundle in arguments.bundle:
        try:
            print(json.dumps(check(bundle), sort_keys=True))
        except (LinkageError, OSError, ValueError, KeyError) as error:
            failed = True
            print(f"linkage: {error}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
