"""Core data model: Claim -> Evidence -> Assessment -> AssuranceResult."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Any, Optional

import numpy as np


class Verdict(str, Enum):
    SUPPORTED = "Supported"              # evidence consistent with the claim: proceed
    CONFLICTED = "Conflicted"            # evidence contradicts the claim: stop and investigate
    UNDETERMINED = "Underdetermined"     # evidence not clear enough: send to a person


class Status(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    INCONCLUSIVE = "inconclusive"


class SourceKind(str, Enum):
    SATELLITE_OPTICAL = "satellite_optical"
    SATELLITE_SAR = "satellite_sar"
    WEATHER = "weather"
    IOT_SENSOR = "iot_sensor"
    DRONE = "drone"
    ENTERPRISE = "enterprise"
    OTHER = "other"


def parse_date(value: Any) -> date:
    """Accept date, datetime, or an ISO string (time part ignored)."""
    if isinstance(value, date):
        return date(value.year, value.month, value.day)
    if isinstance(value, str):
        return date.fromisoformat(value.strip()[:10])
    raise ValueError(f"cannot parse date from {value!r}")


@dataclass
class Claim:
    """What is being asserted about one physical asset (here: one field)."""

    claim_id: str
    field_id: str
    planting_date: date
    crop: Optional[str] = None
    plot_area_ha: Optional[float] = None
    geometry: Optional[dict] = None      # GeoJSON geometry, carried for adapters that need it
    as_of: Optional[date] = None         # decision date: evidence after this date is ignored
    metadata: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict) -> "Claim":
        missing = [k for k in ("claim_id", "field_id", "planting_date") if k not in d]
        if missing:
            raise ValueError(f"claim is missing required fields: {missing}")
        return cls(
            claim_id=str(d["claim_id"]),
            field_id=str(d["field_id"]),
            planting_date=parse_date(d["planting_date"]),
            crop=d.get("crop"),
            plot_area_ha=d.get("plot_area_ha"),
            geometry=d.get("geometry"),
            as_of=parse_date(d["as_of"]) if d.get("as_of") else None,
            metadata=d.get("metadata", {}),
        )

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "field_id": self.field_id,
            "planting_date": self.planting_date.isoformat(),
            "crop": self.crop,
            "plot_area_ha": self.plot_area_ha,
            "as_of": self.as_of.isoformat() if self.as_of else None,
        }


@dataclass
class Evidence:
    """One variable from one source, normalised to a daily series."""

    source_id: str
    kind: SourceKind
    variable: str
    times: np.ndarray                    # datetime64[D], sorted
    values: np.ndarray                   # float
    units: Optional[str] = None
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        self.times = np.asarray(self.times, dtype="datetime64[D]")
        self.values = np.asarray(self.values, dtype=float)
        if self.times.shape != self.values.shape:
            raise ValueError("times and values must have the same length")
        order = np.argsort(self.times, kind="stable")
        self.times, self.values = self.times[order], self.values[order]

    def __len__(self) -> int:
        return int(self.values.size)

    def days_since(self, d: date) -> np.ndarray:
        return (self.times - np.datetime64(d, "D")).astype("timedelta64[D]").astype(float)

    def up_to(self, as_of: Optional[date]) -> "Evidence":
        if as_of is None:
            return self
        keep = self.times <= np.datetime64(as_of, "D")
        return Evidence(self.source_id, self.kind, self.variable, self.times[keep],
                        self.values[keep], self.units, dict(self.meta))

    def summary(self) -> dict:
        n = len(self)
        return {
            "source_id": self.source_id,
            "kind": self.kind.value,
            "variable": self.variable,
            "units": self.units,
            "n_observations": n,
            "first": str(self.times[0]) if n else None,
            "last": str(self.times[-1]) if n else None,
        }


@dataclass
class Assessment:
    """One verifier's judgement of the claim from one piece of evidence."""

    verifier: str
    role: str                            # "primary" can confirm a claim; "secondary" can only add contradiction
    status: Status
    rationale: str
    source_ids: list = field(default_factory=list)
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "verifier": self.verifier,
            "role": self.role,
            "status": self.status.value,
            "rationale": self.rationale,
            "source_ids": self.source_ids,
            "details": self.details,
        }


@dataclass
class AssuranceResult:
    claim: Claim
    verdict: Verdict
    reasons: list
    assessments: list
    evidence_used: list
    warnings: list
    config_digest: str
    version: str

    def to_dict(self) -> dict:
        return {
            "claim": self.claim.to_dict(),
            "verdict": self.verdict.value,
            "reasons": self.reasons,
            "assessments": [a.to_dict() for a in self.assessments],
            "evidence_used": self.evidence_used,
            "warnings": self.warnings,
            "config_digest": self.config_digest,
            "pipeline_version": self.version,
        }
