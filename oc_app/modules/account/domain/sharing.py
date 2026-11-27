"""Rules for private drafts and explicit, version-bound sharing consent."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re


MAX_BODY_BYTES = 64 * 1024
MAX_SUBJECT_CHARS = 160
MAX_RECIPIENTS = 10
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}$")
_SOURCE = re.compile(r"^(?:project://[a-z0-9][a-z0-9._-]{0,31}|team/[A-Za-z0-9][A-Za-z0-9._-]{0,63})$")


@dataclass(frozen=True, slots=True)
class SharingActor:
    owner_ref: str
    interactive: bool = False
    identity_links: tuple[tuple[str, str], ...] = ()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def source_ref(value: str) -> str:
    if not isinstance(value, str) or not _SOURCE.fullmatch(value):
        raise ValueError("share_source_invalid")
    return value


def draft_fields(*, subject: str, body: str, recipients: list[str]) -> dict:
    if (not isinstance(subject, str) or not subject.strip()
            or len(subject) > MAX_SUBJECT_CHARS or any(c in subject for c in "\r\n\x00")):
        raise ValueError("share_subject_invalid")
    if not isinstance(body, str) or "\x00" in body or len(body.encode("utf-8")) > MAX_BODY_BYTES:
        raise ValueError("share_body_invalid_or_large")
    if (not isinstance(recipients, list) or len(recipients) > MAX_RECIPIENTS
            or any(not isinstance(item, str) or not _ID.fullmatch(item) for item in recipients)
            or len(recipients) != len(set(recipients))):
        raise ValueError("share_recipients_invalid")
    return {"subject": subject.strip(), "body": body, "recipients": list(recipients)}


def revision(value: int) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("share_revision_invalid")
    return value


__all__ = [
    "MAX_BODY_BYTES", "MAX_RECIPIENTS", "SharingActor",
    "draft_fields", "revision", "source_ref", "utc_now",
]
