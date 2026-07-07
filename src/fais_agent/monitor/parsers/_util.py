"""Shared helpers used by more than one site parser."""

import hashlib


def make_stable_ref(prefix: str, *parts: str) -> str:
    """Build a stable id from a listing's own text, for sources with no reference number."""
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]
    return f"{prefix}:{digest}"
