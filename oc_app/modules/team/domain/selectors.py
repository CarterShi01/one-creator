"""Pure ProfileDescriptor selector grammar, kept for querying rather than binding.

It used to resolve which resources a role received. Profiles now write their
own equipment, so nothing binds through a selector any more; what remains is
the ability to ask the roster a narrowing question — "everyone in engineering
on a Claude Code hand" — which is a query, and this is still the grammar for it.

Zero dependencies beyond the standard library, deliberately.
"""

from __future__ import annotations

import re
from typing import Any


_TOKEN = re.compile(r"\s*(==|!=|~|\(|\)|\[|\]|,|\*|[A-Za-z0-9_./-]+)")
_KEYWORDS = {"and", "or", "not", "in"}
Selector = tuple[Any, ...]


def parse_selector(expression: str) -> Selector:
    tokens, position = _tokens(expression), 0

    def peek() -> str | None: return tokens[position] if position < len(tokens) else None
    def take(expected: str | None = None) -> str:
        nonlocal position
        current = peek()
        if current is None or expected is not None and current != expected: raise ValueError(f"selector parse expected {expected!r}, got {current!r}")
        position += 1; return current
    def atom() -> Selector:
        current = peek()
        if current == "(": take("("); node = or_(); take(")"); return node
        if current == "*": take("*"); return ("all",)
        key = take()
        if key in _KEYWORDS or key in {"(", ")", "[", "]", ","}: raise ValueError(f"selector expected key, got {key!r}")
        operator = take()
        if operator == "in":
            take("["); values = []
            if peek() != "]":
                values.append(take())
                while peek() == ",": take(","); values.append(take())
            take("]"); return ("cmp", key, "in", values)
        if operator not in {"==", "!=", "~"}: raise ValueError(f"unknown selector operator {operator!r}")
        return ("cmp", key, operator, take())
    def not_() -> Selector: return ("not", not_()) if peek() == "not" and take("not") else atom()
    def and_() -> Selector:
        node = not_()
        while peek() == "and": take("and"); node = ("and", node, not_())
        return node
    def or_() -> Selector:
        node = and_()
        while peek() == "or": take("or"); node = ("or", node, and_())
        return node
    result = or_()
    if position != len(tokens): raise ValueError(f"selector extra tokens: {tokens[position:]}")
    return result


def matches(selector: Selector, context: dict[str, Any]) -> bool:
    tag = selector[0]
    if tag == "all": return True
    if tag == "not": return not matches(selector[1], context)
    if tag == "and": return matches(selector[1], context) and matches(selector[2], context)
    if tag == "or": return matches(selector[1], context) or matches(selector[2], context)
    _, key, operator, value = selector; actual = context.get(key)
    if operator == "==": return actual == value
    if operator == "!=": return actual != value
    if operator == "in": return actual in value
    if operator == "~":
        base = (value[:-2] if value.endswith("/*") else value).rstrip("/")
        return actual is not None and (actual == base or str(actual).startswith(base + "/"))
    raise ValueError(f"unknown selector AST {selector!r}")


def specificity(selector: Selector) -> tuple[int, int, int]:
    comparisons = _comparisons(selector)
    score = sum((10 + str(value).count("/")) if operator in {"==", "in"} else (1 + str(value).count("/")) if operator == "~" else 5
                for _, _key, operator, value in comparisons)
    return (1 if any(item[1] == "name" for item in comparisons) else 0, len(comparisons), score)


def _tokens(expression: str) -> list[str]:
    tokens, index = [], 0
    while index < len(expression):
        match = _TOKEN.match(expression, index)
        if match is None: raise ValueError(f"selector syntax error at {index}: {expression!r}")
        index = match.end(); tokens.append(match.group(1))
    return tokens


def _comparisons(selector: Selector) -> list[Selector]:
    if selector[0] == "cmp": return [selector]
    if selector[0] == "not": return _comparisons(selector[1])
    if selector[0] in {"and", "or"}: return _comparisons(selector[1]) + _comparisons(selector[2])
    return []
