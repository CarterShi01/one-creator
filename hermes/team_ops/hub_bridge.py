"""One-shot JSON adapter running under the pinned Hermes Python environment.

Invoked with a fresh HERMES_HOME by the Team API process; never installs a skill.
"""

from __future__ import annotations

import base64
from contextlib import redirect_stdout
from dataclasses import asdict
import json
import sys


def main() -> None:
    request = json.load(sys.stdin)
    with redirect_stdout(sys.stderr):
        from tools.skills_hub import create_source_router, unified_search
        sources = create_source_router()
        if request["operation"] == "search":
            result = {"results": [asdict(row) for row in unified_search(
                request["query"], sources, source_filter=request.get("source", "all"), limit=12,
            )]}
        else:
            source = next((row for row in sources if row.source_id() == request["source"]), None)
            if source is None:
                raise ValueError("Unknown Hermes Hub source")
            bundle = source.fetch(request["identifier"])
            if bundle is None:
                raise ValueError("Hermes Hub could not fetch this candidate")
            result = {"name": bundle.name, "metadata": bundle.metadata, "files": {
                path: base64.b64encode(body.encode() if isinstance(body, str) else body).decode()
                for path, body in bundle.files.items()
            }}
    json.dump(result, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
