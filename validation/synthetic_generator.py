"""Synthetic field generator for the validation harness.

Produces, for one simulated field, a Claim plus Evidence objects (NDVI and daily rainfall).
The generator knows the truth (healthy, never planted, ...); the pipeline does not.

This is simulated data drawn from assumptions. It is NOT field data.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from phystate import Claim, Evidence, SourceKind

YEAR = 2025
SCENARIOS = ["healthy", "never_planted", "failed_midseason", "misreported_planting_date", "undersized_plot"]
FAILURES = SCENARIOS[1:]


def _sigm(x):
    return 1.0 / (1.0 + np.exp(-x))


def _shape(t, planting_doy, g):
    return _sigm((t - (planting_doy + g["greenup_offset_days"])) / g["greenup_width"]) - _sigm(
        (t - (planting_doy + g["senescence_offset_days"])) / g["senescence_width"]
    )


def doy_to_date(doy: float) -> date:
    return date(YEAR, 1, 1) + timedelta(days=int(doy) - 1)


def simulate_field(scenario, rng, sim, noise_sd, cloud_loss, field_id="sim"):
    """Return (Claim, [Evidence ndvi, Evidence rain]). `sim` holds generator parameters."""
    lo, hi = sim["planting_doy_range"]
    p_claim = int(rng.integers(lo, hi + 1))
    peak = rng.uniform(*sim["peak_ndvi_range"])
    base = rng.uniform(*sim["base_ndvi_range"])

    failure_doy = None
    if scenario == "healthy":
        def curve(t):
            return base + (peak - base) * _shape(t, p_claim, sim)
    elif scenario == "never_planted":
        amp = rng.uniform(*sim["fallow_weed_bump_amplitude"])
        center = rng.uniform(150, 250)

        def curve(t):
            return base + amp * np.exp(-0.5 * ((t - center) / 20.0) ** 2)
    elif scenario == "failed_midseason":
        failure_doy = p_claim + rng.uniform(*sim["failure_start_after_planting"])

        def curve(t):
            healthy = base + (peak - base) * _shape(t, p_claim, sim)
            at_fail = base + (peak - base) * _shape(np.array([failure_doy]), p_claim, sim)[0]
            decayed = base + (at_fail - base) * np.exp(-(t - failure_doy) / sim["failure_decay_days"])
            return np.where(t < failure_doy, healthy, decayed)
    elif scenario == "misreported_planting_date":
        shift = rng.uniform(*sim["date_shift_abs_days"]) * rng.choice([-1.0, 1.0])
        p_true = p_claim + shift

        def curve(t):
            return base + (peak - base) * _shape(t, p_true, sim)
    elif scenario == "undersized_plot":
        frac = rng.uniform(*sim["undersized_crop_fraction"])

        def curve(t):
            return base + frac * (peak - base) * _shape(t, p_claim, sim)
    else:
        raise ValueError(scenario)

    t_all = np.arange(sim["season_start_doy"], sim["season_end_doy"] + 1, sim["revisit_days"], dtype=float)
    keep = rng.random(t_all.size) >= cloud_loss
    t_obs = t_all[keep]
    ndvi = curve(t_obs) + rng.normal(0.0, noise_sd, t_obs.size)
    residual = rng.random(t_obs.size) < sim["residual_cloud_rate"]
    ndvi[residual] -= rng.uniform(0.10, 0.40, int(residual.sum()))
    ndvi = np.clip(ndvi, -0.1, 1.0)

    p_wet = np.full(365, sim["p_wet_normal"])
    if rng.random() < sim["background_dry_spell_prob"]:
        start = int(rng.integers(p_claim + 40, p_claim + 131))
        p_wet[start:start + sim["dry_spell_len_days"]] = sim["p_wet_drought"]
    if scenario == "failed_midseason" and rng.random() < sim["drought_driven_share_of_failures"]:
        f = int(failure_doy)
        p_wet[max(f - sim["drought_lead_days"], 0):f] = sim["p_wet_drought"]
    wet = rng.random(365) < p_wet
    rain = wet * rng.exponential(sim["rain_mean_mm"], 365)

    claim = Claim(
        claim_id=f"{field_id}-{scenario}", field_id=field_id,
        planting_date=doy_to_date(p_claim), as_of=doy_to_date(sim["season_end_doy"]),
    )
    ndvi_ev = Evidence("sim_optical", SourceKind.SATELLITE_OPTICAL, "ndvi",
                       [np.datetime64(doy_to_date(d), "D") for d in t_obs], ndvi, units="index")
    rain_ev = Evidence("sim_weather", SourceKind.WEATHER, "rain_mm",
                       [np.datetime64(doy_to_date(d), "D") for d in range(1, 366)], rain, units="mm")
    return claim, [ndvi_ev, rain_ev]
