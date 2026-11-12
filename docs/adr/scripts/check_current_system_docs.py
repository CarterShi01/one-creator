#!/usr/bin/env python3
"""Check local links and the Product -> Handbook -> Design capability map."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[3]
MAP_START = "<!-- CAPABILITY-MAP:START -->"
MAP_END = "<!-- CAPABILITY-MAP:END -->"
INLINE_LINK = re.compile(
    r"!?\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\s)]+))"
    r"(?:\s+\"[^\"\n]*\")?\s*\)"
)
REFERENCE = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))", re.M)
REFERENCE_LINK = re.compile(r"!?\[([^\]\n]+)\]\[([^\]\n]*)\]")


def prose(text: str) -> str:
    text = re.sub(r"\A---\r?\n.*?\r?\n---(?:\r?\n|$)", "", text, count=1, flags=re.S)
    lines = []
    fence = None
    for line in text.splitlines():
        match = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if match:
            marker = match[1]
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
            continue
        if fence is None:
            lines.append(line)
    return "\n".join(lines)


def links(text: str) -> list[str]:
    text = prose(text)
    result = [match[1] or match[2] for match in INLINE_LINK.finditer(text)]
    definitions = {
        match[1].casefold(): match[2] or match[3]
        for match in REFERENCE.finditer(text)
    }
    for match in REFERENCE_LINK.finditer(text):
        key = (match[2] or match[1]).casefold()
        if key in definitions:
            result.append(definitions[key])
    return result


def anchors(text: str) -> set[str]:
    text = prose(text)
    found = set(re.findall(r'\b(?:id|name)=["\']([^"\']+)["\']', text))
    counts: dict[str, int] = {}
    lines = text.splitlines()
    for index, line in enumerate(lines):
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)(?:\s+#+)?\s*$", line)
        title = heading[1] if heading else None
        if title is None and index + 1 < len(lines) and line.strip():
            if re.fullmatch(r"\s{0,3}(?:=+|-+)\s*", lines[index + 1]):
                title = line.strip()
        if title is None:
            continue
        title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", title)
        title = re.sub(r"<[^>]*>", "", title).replace("`", "")
        slug = "".join(
            character for character in title.lower()
            if character in "-_ " or unicodedata.category(character)[0] in "LN"
        ).replace(" ", "-")
        count = counts.get(slug, 0)
        candidate = f"{slug}-{count}" if count else slug
        while candidate in found:
            count += 1
            candidate = f"{slug}-{count}"
        counts[slug] = count + 1
        found.add(candidate)
    return found


def local_target(root: Path, source: Path, href: str) -> tuple[Path, str] | None:
    parsed = urlsplit(href)
    if parsed.scheme or parsed.netloc:
        return None
    path = unquote(parsed.path)
    target = root / path.lstrip("/") if path.startswith("/") else source.parent / path
    return (target.resolve() if path else source.resolve(), unquote(parsed.fragment))


def check_links(root: Path, files: list[Path]) -> list[str]:
    errors = []
    for source in files:
        text = source.read_text(encoding="utf-8")
        body = prose(text)
        definitions = {match[1].casefold() for match in REFERENCE.finditer(body)}
        for match in REFERENCE_LINK.finditer(body):
            key = (match[2] or match[1]).casefold()
            if key not in definitions:
                errors.append(f"{source.relative_to(root)}: undefined reference link: {key}")
        for href in links(text):
            resolved = local_target(root, source, href)
            if resolved is None:
                continue
            target, fragment = resolved
            if not target.exists():
                errors.append(f"{source.relative_to(root)}: missing link target: {href}")
            elif fragment and target.is_file() and target.suffix == ".md":
                if fragment not in anchors(target.read_text(encoding="utf-8")):
                    errors.append(f"{source.relative_to(root)}: missing heading: {href}")
    return errors


def check_layers(root: Path) -> list[str]:
    errors = []
    required = [
        root / "README.md",
        *(root / "docs" / layer / "README.md" for layer in ("product", "handbook", "design")),
    ]
    for path in required:
        if not path.is_file():
            errors.append(f"missing layer entry: {path.relative_to(root)}")
    if errors:
        return errors
    destinations = {
        resolved[0] for href in links(required[0].read_text(encoding="utf-8"))
        if (resolved := local_target(root, required[0], href)) is not None
    }
    for path in required[1:]:
        if path.resolve() not in destinations:
            errors.append(f"README.md: missing layer navigation: {path.relative_to(root)}")
    maps = []
    for path in sorted((root / "docs" / "product").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        if MAP_START not in text and MAP_END not in text:
            continue
        if text.count(MAP_START) != 1 or text.count(MAP_END) != 1:
            errors.append(f"{path.relative_to(root)}: capability map requires one marker pair")
            continue
        start = text.index(MAP_START) + len(MAP_START)
        end = text.index(MAP_END)
        if start > end:
            errors.append(f"{path.relative_to(root)}: reversed capability map markers")
            continue
        rows = [line for line in text[start:end].splitlines() if line.startswith("|")]
        if len(rows) < 3:
            errors.append(f"{path.relative_to(root)}: capability map has no capability rows")
        for row in rows[2:]:
            targets = [
                target[0] for href in links(row)
                if (target := local_target(root, path, href)) is not None
            ]
            for layer in ("handbook", "design"):
                directory = (root / "docs" / layer).resolve()
                if not any(target.is_relative_to(directory) and target.suffix == ".md" for target in targets):
                    errors.append(f"{path.relative_to(root)}: capability row lacks {layer} journey/contract: {row}")
        maps.append(path)
    if len(maps) != 1:
        errors.append(f"Product must own exactly one current capability map; found {len(maps)}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    root = parser.parse_args().root.resolve()
    files = [root / "README.md"]
    for layer in ("product", "handbook", "design"):
        files.extend(sorted((root / "docs" / layer).rglob("*.md")))
    errors = check_layers(root)
    errors.extend(check_links(root, [path for path in files if path.is_file()]))
    if errors:
        print("\n".join(f"ERROR: {error}" for error in errors))
        return 1
    print(f"PASS: four layer entries, capability map and local links in {len(files)} documents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
