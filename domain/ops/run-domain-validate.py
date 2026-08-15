#!/usr/bin/env python3
"""Run the `ops.validate` each domain declares for itself.

    python3 domain/ops/run-domain-validate.py            # every domain
    python3 domain/ops/run-domain-validate.py workitem   # just one
    python3 domain/ops/run-domain-validate.py --live     # validate configured authority
    python3 domain/ops/run-domain-validate.py --list     # list, don't run

`ops.validate` in `*/domain.yaml` had no executor: it fed the agent-facing
catalog while CI hardcoded its own approximate command list. Two lists for one
thing means gates added to the declared one are never run, and what an agent reads
as "how to validate this domain" is incomplete. This script makes the declaration
the only list — CI calls it, agents read the same manifest.

Failures do not exit early; everything runs and then reports. Exiting early turns
"how many things are broken" into "at least one thing is broken", and whoever is
fixing them needs the former.

stdlib + PyYAML.
"""
import os
import subprocess
import sys
import tempfile
from contextlib import ExitStack

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def domains():
    """Returns `(domain, [commands…])` sorted by domain, for domains declaring
    `ops.validate`."""
    out = []
    for name in sorted(os.listdir(REPO)):
        manifest = os.path.join(REPO, name, "domain.yaml")
        if not os.path.isfile(manifest):
            continue
        with open(manifest, encoding="utf-8") as stream:
            doc = yaml.safe_load(stream) or {}
        commands = ((doc.get("ops") or {}).get("validate")) or []
        if commands:
            out.append((name, list(commands)))
    return out


def main(argv):
    only = [a for a in argv if not a.startswith("-")]
    listing = "--list" in argv
    live = "--live" in argv
    failures = []
    total = 0

    with ExitStack() as stack:
        child_env = os.environ.copy()
        if not listing and not live and not child_env.get("OC_OBJECT_DB_PATH"):
            isolated = stack.enter_context(
                tempfile.TemporaryDirectory(prefix="oc-domain-validate-"))
            child_env["OC_OBJECT_DB_PATH"] = os.path.join(isolated, "oc.db")
            child_env["OC_DOMAIN_VALIDATION_ISOLATED"] = "1"
            print("validation storage: isolated ephemeral Object DB "
                  "(pass --live to validate the configured authority)\n")

        for name, commands in domains():
            if only and name not in only:
                continue
            print("── %s ─────────────────────────────────────────" % name)
            for command in commands:
                total += 1
                if listing:
                    print("   · %s" % command)
                    continue
                done = subprocess.run(command, shell=True, cwd=REPO,      # noqa: S602
                                      capture_output=True, text=True, env=child_env)
                ok = done.returncode == 0
                print("   %s %s" % ("✓" if ok else "✗", command))
                if not ok:
                    tail = (done.stdout or "") + (done.stderr or "")
                    for line in tail.strip().splitlines()[-6:]:
                        print("       %s" % line)
                    failures.append((name, command))

    if listing:
        print("\n共 %d 条声明的校验命令。" % total)
        return 0
    print("\ndomain ops.validate: %d 条 · %d 败" % (total, len(failures)))
    for name, command in failures:
        print("   ✗ %s :: %s" % (name, command))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
