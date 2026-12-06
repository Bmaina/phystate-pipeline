"""Weather-stress verifier (secondary): long dry spells in the growth window.

Weather cannot confirm that a crop was planted. It can only add a contradiction-leaning
signal, which fusion uses to resolve cases the primary evidence leaves ambiguous.
"""

from __future__ import annotations

import numpy as np

from ..schema import Assessment, Status
from .base import Verifier


def longest_run(flags: np.ndarray) -> int:
    flags = np.asarray(flags).astype(np.int8)
    if not flags.any():
        return 0
    edges = np.flatnonzero(np.diff(np.concatenate(([0], flags, [0]))))
    return int((edges[1::2] - edges[0::2]).max())


class WeatherVerifier(Verifier):
    name = "weather_dry_spell"

    def assess(self, claim, evidence, cfg, ctx):
        w = cfg["weather"]
        out = []
        for ev in evidence:
            if ev.variable != w["variable"]:
                continue
            w0, w1 = w["window_days_since_planting"]
            last = min(w1, int(ctx["elapsed_days"]))
            details = {"window_days_since_planting": [w0, last]}

            def done(status, reason, text):
                details["reason"] = reason
                return Assessment(self.name, "secondary", status, text, [ev.source_id], details)

            if last < w0:
                out.append(done(Status.INCONCLUSIVE, "too_early",
                                f"{ev.source_id}: growth window not reached at the decision date"))
                continue
            n_days = last - w0 + 1
            d = ev.days_since(claim.planting_date).astype(int)
            in_win = (d >= w0) & (d <= last)
            grid = np.full(n_days, np.nan)
            grid[d[in_win] - w0] = ev.values[in_win]
            coverage = float(np.isfinite(grid).mean())
            details["coverage_fraction"] = round(coverage, 3)
            if coverage < w["min_coverage_fraction"]:
                out.append(done(Status.INCONCLUSIVE, "coverage",
                                f"{ev.source_id}: only {coverage:.0%} of growth-window days have rainfall data"))
                continue
            dry = np.where(np.isfinite(grid), grid < w["dry_day_mm"], False)  # missing days are not counted dry
            run = longest_run(dry)
            details["longest_dry_run_days"] = run
            details["dry_spell_threshold_days"] = w["dry_spell_threshold_days"]
            if run > w["dry_spell_threshold_days"]:
                out.append(done(Status.CONTRADICTS, "dry_spell",
                                f"{ev.source_id}: a {run}-day dry spell in the growth window is consistent "
                                "with crop failure; it does not confirm one"))
            else:
                out.append(done(Status.INCONCLUSIVE, "no_stress",
                                f"{ev.source_id}: no unusual dry spell (longest {run} days); weather cannot "
                                "confirm a planting claim"))
        return out
