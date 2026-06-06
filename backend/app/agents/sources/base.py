"""Candidate-source abstraction.

A CandidateSource takes an ICP string + a max count and returns a list of raw
candidate dicts (best-effort; may be empty). Sources NEVER raise — failures degrade
to an empty list so the Conviction Engine still runs and reports honestly.

Candidate dict shape (all optional except a name or company):
  {
    "full_name", "title", "company_name", "email", "linkedin_url", "phone",
    "location", "industry", "source", "raw": {...}
  }
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class CandidateSource(ABC):
    name: str = "base"

    @abstractmethod
    async def fetch(self, icp_description: str, limit: int) -> list[dict]:
        ...

    def enabled(self) -> bool:
        return True


def dedupe(candidates: list[dict]) -> list[dict]:
    """De-dupe by (company_name, full_name) case-insensitively, preserving first seen."""
    seen = set()
    out = []
    for c in candidates:
        key = (
            (c.get("company_name") or "").strip().lower(),
            (c.get("full_name") or "").strip().lower(),
        )
        if key == ("", ""):
            # keep things with at least an email/linkedin even if name+company blank
            key = (c.get("email") or c.get("linkedin_url") or id(c),)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out
