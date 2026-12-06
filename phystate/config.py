"""Default configuration. All thresholds are explicit and reported in every result."""

from __future__ import annotations

import copy
import json
from typing import Optional

DEFAULT_CONFIG = {
    "vegetation": {
        # Which evidence the vegetation verifier reads, from any source kind listed.
        "variables": ["ndvi", "evi"],
        "source_kinds": ["satellite_optical", "drone", "other"],
        # Expected crop curve, in days since claimed planting date (generic row-crop shape).
        "greenup_offset_days": 45,
        "greenup_width": 8,
        "senescence_offset_days": 140,
        "senescence_width": 8,
        "reference_peak": 0.82,
        "reference_base": 0.20,
        # Evidence-sufficiency windows (days since planting). A window is only required
        # once the decision date has reached its start.
        "green_window": [20, 70],
        "peak_window": [80, 130],
        "min_obs_per_window": 2,
        "min_obs_total": 3,
        # Divergence thresholds (RMSE between observed and expected NDVI).
        # DEFAULTS CAME FROM A SYNTHETIC CALIBRATION. Recalibrate on labelled fields
        # for your crop, region and sensor before relying on verdicts.
        "t_low": 0.126,
        "t_high": 0.253,
    },
    "weather": {
        "variable": "rain_mm",
        "window_days_since_planting": [60, 130],
        "dry_day_mm": 1.0,
        "dry_spell_threshold_days": 17,      # synthetic calibration default; recalibrate
        "min_coverage_fraction": 0.8,
    },
    # User-supplied threshold rules for any variable/source (IoT, drone, enterprise, ...).
    # See README "Rules". Empty by default; rules are NOT validated by this project.
    "rules": [],
}


def merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path: Optional[str] = None, overrides: Optional[dict] = None) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path:
        with open(path) as fh:
            cfg = merge(cfg, json.load(fh))
    if overrides:
        cfg = merge(cfg, overrides)
    return cfg
