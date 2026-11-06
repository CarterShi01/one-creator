"""Read-only inventory for the OC legacy isolation integration work."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[3]

def main():
    rows = []
    for base in ("oc_app", "storage"):
        for path in (ROOT / base).rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".yaml", ".json", ".sh"}:
                continue
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if re.search(r"hermes|provider_home|adopt_system_jobs", line, re.I):
                    rows.append([str(path.relative_to(ROOT)), number, line])
    print(json.dumps(rows, indent=2))

if __name__ == "__main__":
    main()