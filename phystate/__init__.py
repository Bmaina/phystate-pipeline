"""PhyState: evidence-based verification of claims about physical assets."""

__version__ = "0.1.0"

from .schema import (  # noqa: F401
    Assessment,
    AssuranceResult,
    Claim,
    Evidence,
    SourceKind,
    Status,
    Verdict,
)
from .pipeline import verify, verify_from_specs  # noqa: F401

