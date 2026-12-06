"""Adapter interface: turn any data source into normalised daily Evidence."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from ..schema import Claim, Evidence


class AdapterError(Exception):
    """Raised for a misconfigured adapter or unreadable source (clear message for the user)."""


class EvidenceAdapter(ABC):
    name: ClassVar[str] = "base"

    def __init__(self, config: dict, base_dir: str = "."):
        self.config = config
        self.base_dir = base_dir
        self.warnings: list = []

    @abstractmethod
    def load(self, claim: Claim) -> list:
        """Return a list[Evidence] for this claim. Append human-readable notes to self.warnings."""
