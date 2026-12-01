"""Shared GPCR generic-number display helpers."""
from __future__ import annotations

import re


def display_generic_number(value: str | None) -> str | None:
    """Convert canonical GPCRdb notation such as 3.28x28 to display notation 3x28."""
    if value is None:
        return None
    match = re.fullmatch(r"([^.]+)\.[^x]+x(.+)", value)
    return f"{match.group(1)}x{match.group(2)}" if match else value
