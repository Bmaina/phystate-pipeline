"""Verifier interface: look at the evidence and judge the claim."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from ..schema import Claim


class Verifier(ABC):
    name: ClassVar[str] = "base"

    @abstractmethod
    def assess(self, claim: Claim, evidence: list, cfg: dict, ctx: dict) -> list:
        """Return a list[Assessment]. ctx has 'elapsed_days' (decision date minus planting date)."""
