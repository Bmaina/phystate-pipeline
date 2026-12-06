"""Vegetation-index verifier (primary): is the observed index curve consistent with a crop
planted on the claimed date?

Works on any source that provides an NDVI/EVI-like daily series: satellite optical, drone,
or another source listed in config["vegetation"]["source_kinds"].
"""

from __future__ import annotations

import numpy as np

from ..schema import Assessment, Status
from .base import Verifier


def _sigm(x):
    return 1.0 / (1.0 + np.exp(-x))


def expected_curve(days_since_planting, v: dict):
    d = np.asarray(days_since_planting, dtype=float)
    s = _sigm((d - v["greenup_offset_days"]) / v["greenup_width"]) - _sigm(
        (d - v["senescence_offset_days"]) / v["senescence_width"]
    )
    return v["reference_base"] + (v["reference_peak"] - v["reference_base"]) * s


class VegetationVerifier(Verifier):
    name = "vegetation_curve"

    def assess(self, claim, evidence, cfg, ctx):
        v = cfg["vegetation"]
        out = []
        for ev in evidence:
            if ev.variable not in v["variables"] or ev.kind.value not in v["source_kinds"]:
                continue
            d = ev.days_since(claim.planting_date)
            elapsed = ctx["elapsed_days"]
            windows = {"green": v["green_window"], "peak": v["peak_window"]}
            required = {k: w for k, w in windows.items() if w[0] <= elapsed}
            counts = {k: int(((d >= w[0]) & (d <= w[1])).sum()) for k, w in required.items()}
            details = {"n_obs": len(ev), "required_window_counts": counts}

            def done(status, reason, text):
                details["reason"] = reason
                return Assessment(self.name, "primary", status, text, [ev.source_id], details)

            if not required:
                out.append(done(Status.INCONCLUSIVE, "too_early",
                                f"{ev.source_id}: decision date is only {elapsed:.0f} days after the "
                                "claimed planting date, too early for the vegetation curve to say anything"))
                continue
            short = [k for k, n in counts.items() if n < v["min_obs_per_window"]]
            if short or len(ev) < v["min_obs_total"]:
                out.append(done(Status.INCONCLUSIVE, "coverage",
                                f"{ev.source_id}: too few clear observations in the {', '.join(short) or 'season'} "
                                f"window(s) (counts {counts}); cannot judge the claim"))
                continue

            pred = expected_curve(d, v)
            rmse = float(np.sqrt(np.mean((ev.values - pred) ** 2)))
            details["divergence_rmse"] = round(rmse, 4)
            details["t_low"], details["t_high"] = v["t_low"], v["t_high"]
            if rmse < v["t_low"]:
                out.append(done(Status.SUPPORTS, "consistent",
                                f"{ev.source_id}: {ev.variable} follows the expected crop curve for a "
                                f"{claim.planting_date} planting (divergence {rmse:.3f} < {v['t_low']})"))
            elif rmse > v["t_high"]:
                out.append(done(Status.CONTRADICTS, "divergent",
                                f"{ev.source_id}: {ev.variable} departs strongly from the expected curve for a "
                                f"{claim.planting_date} planting (divergence {rmse:.3f} > {v['t_high']})"))
            else:
                out.append(done(Status.INCONCLUSIVE, "ambiguous",
                                f"{ev.source_id}: divergence {rmse:.3f} is between the support "
                                f"({v['t_low']}) and contradiction ({v['t_high']}) thresholds"))
        return out
