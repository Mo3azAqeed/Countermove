from __future__ import annotations

import re
from datetime import date, datetime, timezone

CODE_RE = re.compile(r"(?i:\b(?:use\s+)?(?:code|promo(?:\s*code)?)\s*[:\-]?\s*)([A-Z][A-Z0-9]{3,15})\b")


def from_epoch(v) -> date | None:
    if v in (None, "", 0):
        return None
    return datetime.fromtimestamp(int(v), tz=timezone.utc).date()


def from_iso(v) -> date | None:
    if not v:
        return None
    return date.fromisoformat(str(v)[:10])


def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def find_code(text: str | None) -> str | None:
    """Pull a discount code like 'use code SARAH15' out of ad or post text."""
    if not text:
        return None
    for m in CODE_RE.finditer(text):
        code = m.group(1)
        if any(ch.isdigit() for ch in code) or code.isupper():
            return code.upper()
    return None


def domain_of(url: str | None) -> str | None:
    if not url:
        return None
    m = re.match(r"^(?:https?://)?(?:www\.)?([^/?#]+)", url.strip())
    return m.group(1).lower() if m else None
