"""Input shapes checked at the edge of the app (Chapter 8, found by DAST).

OWASP ZAP sent a NUL byte (\\x00) in text fields and a claim number too big for the
database column. The hardened app passed both straight to PostgreSQL, which refused
them, and the unhandled error became a 500 (A10:2025 Mishandling of Exceptional
Conditions). These types reject such input before it reaches the database: the caller
gets a 422 that says what was wrong, and nothing crashes.
"""

from typing import Annotated

from fastapi import Path
from pydantic import AfterValidator, Field

# PostgreSQL INTEGER (the type of every id column here) stops at 2**31 - 1.
DB_INT_MAX = 2_147_483_647


def _no_nul(value: str) -> str:
    # PostgreSQL text cannot store NUL bytes; refuse them instead of crashing on them.
    if "\x00" in value:
        raise ValueError("must not contain NUL (0x00) bytes")
    return value


SafeText = Annotated[str, AfterValidator(_no_nul)]
DbId = Annotated[int, Field(gt=0, le=DB_INT_MAX)]
ClaimIdPath = Annotated[int, Path(gt=0, le=DB_INT_MAX)]
