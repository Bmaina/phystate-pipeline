"""verify(): Claim + Evidence -> AssuranceResult."""

from __future__ import annotations

import hashlib
import json
from typing import Iterable, Optional

from .adapters import AdapterError, build_adapter
from .config import DEFAULT_CONFIG, load_config
from .fusion import fuse
from .schema import AssuranceResult, Claim, Evidence
from .verifiers import DEFAULT_VERIFIERS


def _digest(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16]


def verify(claim: Claim, evidence: Iterable[Evidence], config: Optional[dict] = None,
           warnings: Optional[list] = None) -> AssuranceResult:
    from . import __version__

    cfg = config if config is not None else load_config()
    warnings = list(warnings or [])

    ev = []
    dropped = 0
    for e in evidence:
        trimmed = e.up_to(claim.as_of)
        dropped += len(e) - len(trimmed)
        ev.append(trimmed)
    if dropped:
        warnings.append(f"{dropped} observation(s) dated after the decision date were ignored")

    last = [e.times[-1] for e in ev if len(e)]
    if claim.as_of:
        elapsed = (claim.as_of - claim.planting_date).days
    elif last:
        import numpy as np
        elapsed = int((max(last) - np.datetime64(claim.planting_date, "D")).astype(int))
    else:
        elapsed = 0
    ctx = {"elapsed_days": elapsed}

    assessments = []
    for cls in DEFAULT_VERIFIERS:
        assessments += cls().assess(claim, ev, cfg, ctx)

    verdict, reasons = fuse(assessments)

    if (cfg["vegetation"]["t_low"], cfg["vegetation"]["t_high"]) == (
        DEFAULT_CONFIG["vegetation"]["t_low"], DEFAULT_CONFIG["vegetation"]["t_high"]
    ):
        warnings.append(
            "Vegetation thresholds are defaults from a synthetic calibration. Recalibrate on labelled "
            "fields for your crop, region and sensor before relying on verdicts."
        )
    if not ev:
        warnings.append("no evidence was loaded for this claim")

    return AssuranceResult(
        claim=claim, verdict=verdict, reasons=reasons, assessments=assessments,
        evidence_used=[e.summary() for e in ev], warnings=warnings,
        config_digest=_digest(cfg), version=__version__,
    )


def verify_from_specs(claim: Claim, specs: list, config: Optional[dict] = None,
                      base_dir: str = ".") -> AssuranceResult:
    """Load evidence through adapters described by `specs`, then verify."""
    evidence, warnings = [], []
    for spec in specs:
        adapter = build_adapter(spec, base_dir)
        try:
            evidence += adapter.load(claim)
        except AdapterError as exc:
            warnings.append(f"source {spec.get('source_id', spec.get('path', '?'))} failed: {exc}")
        warnings += adapter.warnings
    return verify(claim, evidence, config, warnings)
