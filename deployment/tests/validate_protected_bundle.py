"""Build the protected product for this machine and prove that it runs here.

    python deployment/tests/validate_protected_bundle.py --work <dir> --report <file.json>

This is the real-machine acceptance of ADR 0153 for one platform.  It needs
Python 3.12, ``uv`` and network access, and performs, in order:

``build``        a protected bundle for this machine (the builder imports every
                 entry module with the bundled interpreter — the first real
                 load of the native library on this operating system)
``gate``         the product artifact gate on that bundle
``unit``         ``deployment.tests.test_protect`` (compiles a small product)
``source``       the source twin of the same revision (``--source-product``)
``equivalence``  every OC App check on both bundles; verdicts must agree
``live``         create a local Instance from the protected bundle, start its
                 services, keep them answering the live probe, stop

Every step is recorded in the report; the exit status is non-zero when any
step fails.  ``--skip`` leaves named steps out.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from deployment.native import build_bundle  # noqa: E402
from deployment.native.bundle import site_paths  # noqa: E402

STEPS = ("build", "gate", "unit", "source", "equivalence", "live")


def _run(command: list[str], *, cwd: Path = ROOT, env: dict | None = None,
         timeout: int = 3600) -> tuple[bool, str]:
    try:
        completed = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                                   timeout=timeout, check=False, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as error:
        return False, f"timed out after {timeout}s: {str(error.stdout or '')[-1500:]}"
    return completed.returncode == 0, (completed.stdout + completed.stderr)[-4000:]


def _bundle_environment(bundle: Path) -> dict[str, str]:
    environment = {name: os.environ[name] for name in (
        "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR",
        "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "USERNAME", "HOME") if name in os.environ}
    environment.update(
        PYTHONPATH=os.pathsep.join(map(str, (bundle / "product", *site_paths(bundle / "envs" / "core")))),
        PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    return environment


def _interpreter(bundle: Path) -> Path:
    return bundle / "python" / ("python.exe" if os.name == "nt" else "bin/python3")


def _build(output: Path, target: str, release_id: str, *, source: bool) -> tuple[bool, str]:
    command = [sys.executable, str(ROOT / "deployment" / "native" / "build_bundle.py"),
               "--output", str(output), "--platform", target, "--release-id", release_id, "--replace"]
    return _run(command + (["--source-product"] if source else []))


def _live(bundle: Path, work: Path, *, observation_seconds: int = 90) -> tuple[bool, str]:
    """Create, start, observe and stop a local Instance from the protected bundle."""
    if type(observation_seconds) is not int or not 90 <= observation_seconds <= 12 * 3600:
        raise ValueError("live observation must be between 90 seconds and 12 hours")
    python = str(_interpreter(bundle))
    environment = _bundle_environment(bundle)
    home = work / "live"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    if os.name != "nt":
        os.chmod(home, 0o700)
    key = home / "handoff.pem"
    ok, detail = _run([python, "-s", "-c", (
        "import sys\n"
        "from cryptography.hazmat.primitives import serialization\n"
        "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey\n"
        "open(sys.argv[1], 'wb').write(Ed25519PrivateKey.generate().public_key().public_bytes(\n"
        "    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))\n"),
        str(key)], cwd=home, env=environment)
    if not ok:
        return False, "handoff key: " + detail
    instance = home / "instance"
    control = [python, "-s", "-m", "deployment.native"]
    # A throwaway official origin: nothing here contacts the real official Home.
    ok, detail = _run([*control, "create", "--root", str(instance), "--official-home",
                       "https://home.invalid", "--handoff-public-key-file", str(key)],
                      cwd=home, env=environment, timeout=900)
    if not ok:
        return False, "create: " + detail
    try:
        ok, detail = _run([*control, "start", "--root", str(instance)], cwd=home, env=environment,
                          timeout=1500)
        if not ok:
            return False, "start: " + detail
        status = json.loads(detail.strip().splitlines()[-1])
        services = {name: value.get("state") for name, value in status.get("services", {}).items()}
        if not status.get("ready") or set(services.values()) != {"healthy"}:
            return False, f"not ready: {services}"
        # Stay up long enough for in-process background work (the Work
        # dispatch sweeper) to run, while answering the live probe.
        import urllib.request
        probes = 0
        deadline = time.monotonic() + observation_seconds
        while time.monotonic() < deadline:
            time.sleep(10)
            try:
                with urllib.request.urlopen(status["origin"] + "/health/live", timeout=10) as reply:
                    probes += reply.status == 200
            except OSError:
                pass
        tracebacks = sum(path.read_text(encoding="utf-8", errors="replace").count("Traceback")
                         for path in (instance / "state" / "logs").glob("*.log"))
        if probes < 3 or tracebacks:
            return False, f"live probes answered: {probes}; tracebacks in logs: {tracebacks}"
        return True, (f"services {sorted(services)} healthy for {observation_seconds}s; "
                      f"{probes} live probes; no tracebacks")
    finally:
        _run([*control, "stop", "--root", str(instance)], cwd=home, env=environment, timeout=300)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--skip", action="append", default=[], choices=STEPS)
    parser.add_argument("--observe-seconds", type=int, default=90,
                        help="live health/background-work observation, 90 seconds to 12 hours")
    arguments = parser.parse_args()
    if not 90 <= arguments.observe_seconds <= 12 * 3600:
        parser.error("--observe-seconds must be between 90 and 43200")
    target = build_bundle.host_platform_name()
    work = arguments.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=False).stdout.strip()
    release_id = f"0.0.0-{(revision if len(revision) == 40 else '0' * 40)[:12]}"
    protected, source = work / "protected", work / "source"
    report: dict = {"platform": target, "machine": platform.platform(), "python": sys.version.split()[0],
                    "revision": revision, "steps": {}}

    def step(name: str, action) -> bool:
        if name in arguments.skip:
            report["steps"][name] = {"ok": None, "detail": "skipped"}
            return True
        started = time.monotonic()
        try:
            ok, detail = action()
        except Exception as error:  # a broken step is a failed step, not a crashed report
            ok, detail = False, f"{type(error).__name__}: {error}"
        report["steps"][name] = {"ok": ok, "seconds": round(time.monotonic() - started, 1),
                                 "detail": detail[-3000:]}
        print(f"[{name}] {'ok' if ok else 'FAILED'} ({report['steps'][name]['seconds']}s)", flush=True)
        if not ok:
            print(detail[-3000:], flush=True)
        return ok

    if target is None:
        report["steps"]["build"] = {"ok": False, "detail": "this machine is not a bundle platform"}
    elif step("build", lambda: _build(protected, target, release_id, source=False)):
        manifest = json.loads((protected / "runtime.json").read_text(encoding="utf-8"))
        report["protection"] = manifest.get("protection")
        step("gate", lambda: _run([sys.executable, str(ROOT / "tools/verification/product_artifact_gate.py"),
                                   "--directory", str(protected / "product")]))
        def protected_unit() -> tuple[bool, str]:
            environment = _bundle_environment(protected)
            environment["PYTHONPATH"] = os.pathsep.join(
                (str(ROOT), environment["PYTHONPATH"]))
            return _run([str(_interpreter(protected)), "-s", "-m", "unittest",
                         "deployment.tests.test_protect"], env=environment)

        step("unit", protected_unit)
        if step("source", lambda: _build(source, target, release_id, source=True)):
            step("equivalence", lambda: _run(
                [sys.executable, str(ROOT / "deployment/tests/check_protected_equivalence.py"),
                 "--protected", str(protected), "--source", str(source)], timeout=5400))
        step("live", lambda: _live(protected, work, observation_seconds=arguments.observe_seconds))
    report["ok"] = all(value["ok"] is not False for value in report["steps"].values()) \
        and bool(report["steps"])
    arguments.report.parent.mkdir(parents=True, exist_ok=True)
    arguments.report.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({name: value["ok"] for name, value in report["steps"].items()}), flush=True)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
