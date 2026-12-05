"""Version parsing and comparison for iOS-style version strings ("18.2", "18.2.1", "17.7 (a)")."""

from __future__ import annotations

import re
from typing import Optional, Tuple

_NUM = re.compile(r"\d+")


def parse_version(value: Optional[str]) -> Tuple[int, ...]:
    """Return a tuple of ints for a version string; empty tuple when nothing numeric is found.

    Trailing Rapid Security Response suffixes such as "(a)" are ignored.
    """
    if not value:
        return ()
    core = str(value).split("(")[0].strip()
    return tuple(int(n) for n in _NUM.findall(core))


def _pad(a: Tuple[int, ...], b: Tuple[int, ...]):
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)), b + (0,) * (n - len(b))


def compare_versions(a: Optional[str], b: Optional[str]) -> int:
    """Return -1, 0 or 1. "18.2" equals "18.2.0". Unparseable values sort lowest."""
    pa, pb = _pad(parse_version(a), parse_version(b))
    return (pa > pb) - (pa < pb)


def is_older(version: Optional[str], target: str) -> bool:
    """True when `version` is parseable and strictly older than `target`."""
    return bool(parse_version(version)) and compare_versions(version, target) < 0
