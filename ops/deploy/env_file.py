"""Small, provider-neutral helpers for reviewed deployment env updates."""

from __future__ import annotations


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def values(lines: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in lines:
        raw = line.removeprefix("export ")
        if "=" not in raw or raw.lstrip().startswith("#"):
            continue
        name, value = raw.split("=", 1)
        if name.strip():
            result[name.strip()] = _unquote(value)
    return result


def render(lines: list[str], updates: dict[str, str], *, heading: str) -> str:
    pending = dict(updates)
    rendered: list[str] = []
    for line in lines:
        raw = line.removeprefix("export ")
        name = raw.split("=", 1)[0].strip() if "=" in raw else ""
        if name in pending:
            rendered.append(f"{name}={pending.pop(name)}")
        else:
            rendered.append(line)
    if pending:
        if rendered and rendered[-1]:
            rendered.append("")
        rendered.append(f"# {heading}")
        rendered.extend(f"{name}={value}" for name, value in pending.items())
    return "\n".join(rendered).rstrip() + "\n"


__all__ = ["render", "values"]
