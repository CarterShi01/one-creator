"""Context ref parsing boundary for runtime readers.

ADR 0100 adds subject/root/branch semantics on top of existing URI refs.  This
module keeps that attribution in one place while preserving the old reader
behaviour: syntax errors and authorization failures are still handled by the
scheme handlers and surface as the same `not_found` shape.

★ M4 收口(ADR 0100 ⑨):`subject` **不再在这里硬编码**,改从声明侧读门
  `context/api.py::subject_for_ref()` 取 —— 它由各 `domain.yaml` 的 `carriers[]` 派生。
  此前这里自持一份 scheme→subject 映射,那是同一个轴的**第二个真相**
  (协议 §2.1 违反,与 memory 双轨 M6 #1 同形)。

  收口当场抓到那份硬编码的一个真 bug:`memory://<project>` 是项目记忆的**等价简写**
  (`context/api.py::_MEMORY_SHORTHAND`,注册表 `project-memory` 模板的 description
  也这么写),而旧代码按 `netloc == "project"` 判,于是简写被判成了 `principal`。
  派生版按模板判,简写与全写同归 `project`。

  取不到声明侧时返回 `None`(= 不知道),**不退回硬编码** —— 猜一个主体比说不知道更糟,
  而 `None` 与「未注册 scheme」同貌,合 fail-closed(ADR 0078)。
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Callable, Iterable, Optional
from urllib.parse import ParseResult, urlparse

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _declaration_api():
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from context import api                      # noqa: PLC0415
    return api


@dataclass(frozen=True)
class ContextRef:
    raw: str
    parsed: ParseResult
    scheme: str
    subject: Optional[str]
    position: str
    root_ref: Optional[str]
    declaration: Optional[dict]


def parse_any(value) -> ContextRef:
    raw = str(value or "").strip()
    parsed = urlparse(raw)
    return ContextRef(
        raw=raw,
        parsed=parsed,
        scheme=parsed.scheme,
        subject=_subject(parsed),
        position=_position(parsed),
        root_ref=_root_ref(parsed),
        declaration=None,
    )


class ContextRefResolver:
    def __init__(self, schemes: Iterable[str] | Callable[[], Iterable[str]],
                 declaration_api=None):
        self._schemes = schemes
        self._declaration_api = declaration_api

    def _scheme_set(self):
        value = self._schemes() if callable(self._schemes) else self._schemes
        return set(value or [])

    def resolve(self, value) -> Optional[ContextRef]:
        ref = parse_any(value)
        if not ref.scheme or ref.scheme not in self._scheme_set():
            return None
        return ContextRef(
            raw=ref.raw,
            parsed=ref.parsed,
            scheme=ref.scheme,
            subject=ref.subject,
            position=ref.position,
            root_ref=ref.root_ref,
            declaration=self._declaration(ref.raw),
        )

    def _declaration(self, raw):
        try:
            api = self._declaration_api() if callable(self._declaration_api) else self._declaration_api
            return api.parse_ref(raw) if api is not None else None
        except Exception:  # noqa: BLE001 - declaration lookup must not change read behaviour
            return None


def _parts(parsed):
    return [part for part in parsed.path.split("/") if part]


def _subject(parsed):
    """ref → subject。**唯一依据是声明侧的 `carriers[]`**,本模块不持副本(见模块 docstring)。"""
    try:
        return _declaration_api().subject_for_ref(parsed.geturl())
    except Exception:      # noqa: BLE001 —— 声明侧不可达时说「不知道」,不猜
        return None


def _position(parsed):
    if parsed.scheme == "work":
        return "root" if len(_parts(parsed)) <= 1 else "branch"
    if parsed.scheme == "memory" and parsed.netloc == "global":
        name = (_parts(parsed) or ["MEMORY.md"])[0]
        return "root" if name in {"MEMORY.md", "USER.md"} else "branch"
    return "unknown"


def _root_ref(parsed):
    if parsed.scheme == "work":
        parts = _parts(parsed)
        if parsed.netloc and parts:
            return "work://%s/%s" % (parsed.netloc, parts[0])
    if parsed.scheme == "memory" and parsed.netloc == "project":
        return "memory://global/MEMORY.md"
    return None
