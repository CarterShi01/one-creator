"""Build UI alone, prove root-denied imports, then test fake-native transport."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

UI = Path(__file__).resolve().parents[1]


def main():
    work = Path(tempfile.mkdtemp(prefix="hermes-ui-stage2-"))
    ui = work / "hermes/ui"
    shutil.copytree(UI, ui, ignore=shutil.ignore_patterns("node_modules", "dist", "__pycache__"))
    # Only Hermes code is present. No product/shared sources or parent modules.
    shutil.copytree(UI.parent / "mock", work / "hermes/mock",
                    ignore=shutil.ignore_patterns("__pycache__"))
    rows = []

    def run(name, command, *, denied=False):
        log = work / (name + ".log")
        with log.open("w") as stream:
            result = subprocess.run(command, cwd=ui, stdout=stream, stderr=subprocess.STDOUT)
        text = log.read_text(errors="replace")
        passed = (result.returncode != 0 and "outside its own root denied" in text
                  if denied else result.returncode == 0)
        rows.append(dict(name=name, exit=result.returncode, passed=passed, log=str(log)))
        (work / "results.json").write_text(json.dumps(rows, indent=2))
        print(name, "PASS" if passed else "FAIL", log, flush=True)
        if not passed:
            raise RuntimeError(text[-6000:])

    print("EVIDENCE", work, flush=True)
    run("npm-ci", ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"])
    run("node-tests", ["npm", "test"])
    run("build", ["npm", "run", "build"])
    # An otherwise valid external module must fail in the actual Vite graph.
    (work / "outside.ts").write_text("console.log('outside source must not run');\n")
    entry = ui / "main.tsx"
    original = entry.read_bytes()
    try:
        entry.write_bytes(b'import "../../outside.ts";\n' + original)
        run("outside-import-denied", ["npm", "run", "build"], denied=True)
    finally:
        entry.write_bytes(original)
    run("rebuild", ["npm", "run", "build"])
    run("fake-native-transport", [sys.executable, "-B", "scripts/check-facade.py", "--http"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())