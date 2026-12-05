"""Error types for deterministic, attributable failure reporting.
Baysöz Labs <baysozlabs@proton.me>.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class NathistInputError(Exception):
    """Raised when an input document cannot be decoded into the canonical model."""

    code: str
    message: str
    path: str = "$"

    def __str__(self) -> str:
        return f"{self.code} at {self.path}: {self.message}"

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "path": self.path}
