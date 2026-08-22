"""Build or validate propose-only Project Intent Dream packets."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..models.entities import IntentNode
from ..models.graph import dream_packet


def load_rows(path: str) -> list[dict]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = document.get("nodes") if isinstance(document, dict) else document
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("input must be a JSON node array or an object with nodes[]")
    return rows


def validate_result(result: object, packet: dict) -> list[str]:
    if not isinstance(result, dict): return ["dream result must be an object"]
    errors = []
    if result.get("protocol") != "oc.project-intent.dream/v1": errors.append("protocol must be oc.project-intent.dream/v1")
    if result.get("mode") != "propose-only": errors.append("mode must remain propose-only")
    if result.get("input_fingerprint") != packet.get("input_fingerprint"): errors.append("input_fingerprint is stale or missing")
    if result.get("canonical_write") not in (None, False): errors.append("canonical_write must be false")
    proposals = result.get("proposals")
    if not isinstance(proposals, list): return errors + ["proposals must be an array"]
    allowed = set(packet["proposal_schema"]["allowed_actions"])
    for index, proposal in enumerate(proposals):
        label = "proposals[%d]" % index
        if not isinstance(proposal, dict): errors.append(label + " must be an object"); continue
        missing = [key for key in ("action", "reason", "source_refs", "confidence") if key not in proposal]
        if missing: errors.append("%s missing %s" % (label, missing))
        if proposal.get("action") not in allowed: errors.append(label + " has unknown action")
        if proposal.get("confidence") not in ("low", "medium", "high"): errors.append(label + " has invalid confidence")
        if not isinstance(proposal.get("source_refs"), list) or any(not isinstance(ref, str) or not ref.strip() for ref in proposal.get("source_refs") or []): errors.append(label + ".source_refs must contain non-empty refs")
        if not str(proposal.get("reason") or "").strip(): errors.append(label + ".reason must be non-empty")
    return errors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project")
    parser.add_argument("--input")
    parser.add_argument("--validate-result")
    args = parser.parse_args(argv)
    if not args.project or not args.input: parser.error("--project and --input are required")
    packet = dream_packet(args.project, [IntentNode.model_validate(row) for row in load_rows(args.input)])
    if args.validate_result:
        errors = validate_result(json.loads(Path(args.validate_result).read_text(encoding="utf-8")), packet)
        print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False, indent=2)); return 0 if not errors else 1
    print(json.dumps(packet, ensure_ascii=False, indent=2)); return 0


if __name__ == "__main__": raise SystemExit(main())
