#!/usr/bin/env python3
"""Join what each layer already publishes into one read-only locator index.

This compiler produces **no new facts**. Every entry is a projection of a
declaration some other layer already owns, and carries the provenance needed to
get back to that owner. It exists for two reasons that reuse cannot solve:

* the sources total several hundred KB, far past what any answer should cost;
* a Hand is installed on any machine in any workspace, so it usually cannot
  read this repository at all -- the data has to be delivered to it.

Three structural rules keep it from growing back into a system model:

1. **No edges.** No axes, no dependency graph, no inferred relations. Entries
   only carry identifiers that their owners already declared.
2. **Whitelisted inputs.** Every read goes through ``_read``, which refuses any
   path outside ``SOURCES``. Hand-writing a classification table to patch a
   join that does not resolve is therefore impossible, not merely discouraged.
3. **Ambiguities are reported, never guessed.** A join that does not resolve is
   a fact about the system worth surfacing, not a hole to fill in.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "brain-mcp" / "app" / "semantic" / "dist" / "self-index.v1.json"
SCHEMA = "oc.self-index/1"
STORAGE_SCHEME = "storage://"
FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# The only files this compiler may read. Adding a source is a deliberate act.
SOURCES: tuple[str, ...] = (
    "storage/core/layout.yaml",
    ".gen/domain-surfaces.v2.json",
    ".gen/mcp-client-manifest.v1.json",
    "agent-profile/.gen/release/catalog.json",
    "brain-mcp/app/semantic/cards/*/*.yaml",
    # Chapters live one directory deep, one directory per branch. A flat
    # `docs/design/*.md` matched only the index, the glossary and a template, so
    # every single domain reported "no design chapter declares this domain" —
    # a self-check gone blind to exactly the thing it checks. The pattern is
    # `*/*.md` rather than `**/*.md` because the top-level files are deliberately
    # not chapters, and because `Path.match` does not treat `**` the way `glob`
    # does — the two would then disagree about what is a declared source.
    "docs/design/*/*.md",
    "distribution/entrypoints/specs/*.md",
)


class InputNotDeclared(RuntimeError):
    """Raised when the compiler is asked to read outside its whitelist."""


def _allowed(rel: str) -> bool:
    return any(Path(rel).match(pattern) for pattern in SOURCES)


def _read(rel: str) -> str:
    if not _allowed(rel):
        raise InputNotDeclared(
            f"{rel} is not a declared source; add it to SOURCES deliberately "
            "rather than reaching for it")
    return (REPO / rel).read_text(encoding="utf-8")


def _expand(pattern: str) -> list[str]:
    if "*" not in pattern:
        return [pattern]
    return sorted(p.relative_to(REPO).as_posix() for p in REPO.glob(pattern))


def _frontmatter(rel: str) -> Mapping[str, Any]:
    match = FRONTMATTER.match(_read(rel))
    return (yaml.safe_load(match.group(1)) or {}) if match else {}


def _digest(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


# A locator carries an address and one line, never the body: the body is read
# on demand from the owner this entry points at.
SUMMARY_LIMIT = 160


def _line(value: Any) -> str | None:
    if not value:
        return None
    text = " ".join(str(value).split())
    return text if len(text) <= SUMMARY_LIMIT else text[:SUMMARY_LIMIT - 1] + "…"


def _consumed_digest(rel: str) -> str:
    """Digest what this compiler actually consumes, not the whole file.

    Markdown sources are read for their frontmatter only. Digesting the full
    text would mark the index stale on any prose edit anywhere in docs/design/,
    which trains people to re-run the gate without reading it -- the fastest way
    to make a drift gate meaningless.
    """
    if rel.endswith(".md"):
        match = FRONTMATTER.match(_read(rel))
        return _digest(match.group(1) if match else "")
    return _digest(_read(rel))


def _store_id(path: str) -> str | None:
    if not str(path).startswith(STORAGE_SCHEME):
        return None
    return str(path)[len(STORAGE_SCHEME):].split("#", 1)[0]


def _entry(ref: str, layer: str, artifact: str, pointer: str,
           **fields: Any) -> dict[str, Any]:
    entry = {"ref": ref, "layer": layer}
    entry.update({k: v for k, v in fields.items() if v not in (None, (), [], "")})
    entry["provenance"] = {"artifact": artifact, "pointer": pointer}
    return entry


def _stores() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    rel = "storage/core/layout.yaml"
    document = yaml.safe_load(_read(rel)) or {}
    entries, by_id = [], {}
    for index, store in enumerate(document.get("stores") or ()):
        custody = store.get("custody") or {}
        record = {
            "authority": store.get("authority"),
            "scope": store.get("scope"),
            "path": store.get("path"),
            "custody": custody.get("role"),
            "durability": custody.get("durability"),
            "recovery": (store.get("recovery") or {}).get("strategy"),
        }
        by_id[str(store["id"])] = record
        entries.append(_entry(f"store://{store['id']}", "L-1", rel,
                              f"stores[{index}]", **record))
    return entries, by_id


def _concepts() -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    entries, by_domain = [], {}
    for rel in _expand("brain-mcp/app/semantic/cards/*/*.yaml"):
        card = yaml.safe_load(_read(rel)) or {}
        ref = f"concept://{card['id']}"
        domain = card.get("domain")
        if domain:
            by_domain.setdefault(str(domain), []).append(ref)
        entries.append(_entry(
            ref, "concept", rel, card["id"],
            title=card.get("title"), summary=_line(card.get("summary")),
            domain=domain, aliases=card.get("aliases"),
            # `not` is the half of a definition that prevents the common
            # mistake; it is declared on every card and had no reader until now.
            **{"not": card.get("not")},
            source_refs=card.get("source_refs")))
    return entries, by_domain


def _canon() -> tuple[list[dict[str, Any]], dict[str, list[str]], list[str]]:
    entries, by_domain, undeclared = [], {}, []
    for rel in _expand("docs/design/*/*.md"):
        front = _frontmatter(rel)
        slug = front.get("canon") or front.get("canon_ref")
        if not slug or front.get("doc") != "design":
            continue
        ref = f"canon://{slug}"
        domains = [str(d) for d in (front.get("domains") or ())]
        for domain in domains:
            by_domain.setdefault(domain, []).append(ref)
        if not domains:
            undeclared.append(ref)
        entries.append(_entry(
            ref, "canon", rel, slug, path=rel, title=front.get("title"),
            summary=_line(front.get("summary")), status=front.get("status"),
            canonical=bool(front.get("canon")), domains=domains,
            adrs=front.get("adrs")))
    return entries, by_domain, sorted(set(undeclared))


def _wire() -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    rel = ".gen/mcp-client-manifest.v1.json"
    manifest = json.loads(_read(rel))
    entries, by_domain = [], {}
    for kind, pointer in (("operations", "operations"), ("resources", "resources")):
        for index, item in enumerate(manifest.get(kind) or ()):
            ref = str(item["ref"])
            if ref.startswith("domain://"):
                by_domain.setdefault(ref.split("://", 1)[1].split("/", 1)[0],
                                     []).append(ref)
            entries.append(_entry(
                ref, "L1a", rel, f"{pointer}[{index}]",
                primitive=item.get("primitive"), server=item.get("server"),
                wire_name=item.get("wire_name"),
                uri_template=item.get("uri_template")))
    return entries, by_domain


def _profiles() -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    rel = "agent-profile/.gen/release/catalog.json"
    catalog = json.loads(_read(rel))
    entries, by_domain = [], {}
    for index, profile in enumerate(catalog.get("profiles") or ()):
        identity = profile.get("identity") or {}
        operations = [str(op["ref"])
                      for op in (profile.get("requirements") or {}).get("operations") or ()]
        for op in operations:
            if op.startswith("domain://"):
                by_domain.setdefault(op.split("://", 1)[1].split("/", 1)[0],
                                     []).append(str(profile["ref"]))
        entries.append(_entry(
            str(profile["ref"]), "L1b", rel, f"profiles[{index}]",
            kind=profile.get("kind"), title=identity.get("display_name"),
            summary=_line(identity.get("discovery_description")),
            hands=(profile.get("applicability") or {}).get("hands"),
            operations=operations))
    return entries, by_domain


def _entrypoints() -> list[dict[str, Any]]:
    entries = []
    for rel in _expand("distribution/entrypoints/specs/*.md"):
        front = _frontmatter(rel)
        oc = front.get("oc") or {}
        if not oc.get("ref"):
            continue
        requirements = oc.get("requirements") or {}
        entries.append(_entry(
            str(oc["ref"]), "L3", rel, Path(rel).stem,
            summary=_line(front.get("description")),
            argument_hint=front.get("argument-hint"),
            operations=list(requirements.get("operations") or ()),
            resources=list(requirements.get("resources") or ())))
    return entries


def _domains(stores: Mapping[str, Any], concepts: Mapping[str, list[str]],
             canon: Mapping[str, list[str]], wire: Mapping[str, list[str]],
             profiles: Mapping[str, list[str]]) -> tuple[list[dict[str, Any]],
                                                         list[dict[str, str]]]:
    rel = ".gen/domain-surfaces.v2.json"
    catalog = json.loads(_read(rel))
    entries, gaps = [], []
    for index, surface in enumerate(catalog.get("domains") or ()):
        truth = surface.get("truth") or {}
        owner = str(truth.get("owner"))
        used = sorted({sid for sid in (_store_id(p) for p in truth.get("paths") or ())
                       if sid})
        entries.append(_entry(
            f"domain://{owner}", "L0", rel, f"domains[{index}]",
            owner=owner, title=surface.get("title"),
            summary=_line(surface.get("summary")),
            truth={"kind": truth.get("kind"), "paths": list(truth.get("paths") or ())},
            stores=[{"ref": f"store://{sid}", **stores[sid]} for sid in used],
            operator=(surface.get("operator") or {}).get("id"),
            wire=sorted(set(wire.get(owner, ()))),
            profiles=sorted(set(profiles.get(owner, ()))),
            canon=sorted(set(canon.get(owner, ()))),
            concepts=sorted(set(concepts.get(owner, ())))))
        if not canon.get(owner):
            gaps.append({"ref": f"domain://{owner}",
                         "gap": "no design chapter declares this domain"})
        if not concepts.get(owner):
            gaps.append({"ref": f"domain://{owner}",
                         "gap": "no semantic card declares this domain"})
        if not used and truth.get("kind") == "sqlite-store":
            gaps.append({"ref": f"domain://{owner}",
                         "gap": "sqlite-store truth names no storage:// store"})
    return entries, gaps


def build() -> dict[str, Any]:
    stores, store_index = _stores()
    concepts, concepts_by_domain = _concepts()
    canon, canon_by_domain, canon_undeclared = _canon()
    wire, wire_by_domain = _wire()
    profiles, profiles_by_domain = _profiles()
    domains, gaps = _domains(store_index, concepts_by_domain, canon_by_domain,
                             wire_by_domain, profiles_by_domain)
    known = {entry["ref"].split("://", 1)[1] for entry in domains}
    gaps.extend({"ref": f"concept-domain://{name}",
                 "gap": "semantic cards declare a domain that is not a Domain id"}
                for name in sorted(set(concepts_by_domain) - known))
    entries = [*stores, *domains, *wire, *profiles, *_entrypoints(), *canon, *concepts]

    sources = []
    for pattern in SOURCES:
        for rel in _expand(pattern):
            sources.append({"artifact": rel, "digest": _consumed_digest(rel)})
    ambiguities = [*gaps, *({"ref": ref, "gap": "chapter declares no domains"}
                            for ref in canon_undeclared)]

    document = {
        "schema": SCHEMA,
        "sources": sources,
        "layers": [
            {"id": "L-1", "answers": "数据在哪个 store,谁托管,挂了怎么恢复"},
            {"id": "L0", "answers": "哪个一级公民,归谁管,有什么对象与操作"},
            {"id": "L1a", "answers": "线上实际暴露哪个能力,属于哪台服务"},
            {"id": "L1b", "answers": "哪个 Agent 身份该做这件事"},
            {"id": "L3", "answers": "用户从哪条命令进入,那条命令要什么能力"},
            {"id": "concept", "answers": "这个词是什么、不是什么"},
            {"id": "canon", "answers": "权威章节在哪,由哪些 ADR 塑造"},
        ],
        "entries": entries,
        "ambiguities": ambiguities,
    }
    document["content_digest"] = _digest(
        json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return document


def render(document: Mapping[str, Any]) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(list(argv) if argv is not None else None)
    output = Path(args.out)
    rendered = render(build())
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            print(f"✗ self-index is stale: {output}")
            return 1
        print(f"✓ self-index is up to date: {output}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"✓ wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
