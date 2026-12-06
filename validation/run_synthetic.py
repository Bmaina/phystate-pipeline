"""
Synthetic logic check that exercises the real phystate pipeline.

Simulated fields (healthy + four failure scenarios) are passed through phystate.verify(),
the same code path used on real evidence. Thresholds are calibrated on a separate
healthy-only set, never on the test fields.

THIS IS NOT FIELD EVIDENCE. The data are generated from assumptions the detector shares,
so clean separation in easy conditions is expected. No real crop-field benchmark has been run.

Modes compared on the same simulated fields:
    satellite : NDVI only
    combined  : NDVI + weather (weather is secondary: it can only resolve ambiguous NDVI)
Weather alone cannot issue a verdict in this pipeline by design.

USAGE (repo root):  python validation/run_synthetic.py [--quick] [--out validation/results]
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from synthetic_generator import FAILURES, SCENARIOS, simulate_field  # noqa: E402

from phystate import verify  # noqa: E402
from phystate.config import load_config  # noqa: E402

VERDICTS = ["Supported", "Conflicted", "Underdetermined"]
MODES = ["satellite", "combined"]

SIM = {
    "master_seed": 20261204,
    "n_per_scenario": 1000,
    "n_per_scenario_sweep": 300,
    "calibration_n_healthy": 2000,
    "season_start_doy": 90, "season_end_doy": 300, "revisit_days": 5,
    "cloud_loss": 0.60, "residual_cloud_rate": 0.05, "ndvi_noise_sd": 0.05,
    "planting_doy_range": [100, 140],
    "peak_ndvi_range": [0.75, 0.90], "base_ndvi_range": [0.15, 0.25],
    "greenup_offset_days": 45, "greenup_width": 8,
    "senescence_offset_days": 140, "senescence_width": 8,
    "failure_start_after_planting": [50, 120], "failure_decay_days": 12,
    "date_shift_abs_days": [10, 40], "undersized_crop_fraction": [0.25, 0.55],
    "fallow_weed_bump_amplitude": [0.0, 0.15],
    "p_wet_normal": 0.30, "p_wet_drought": 0.08, "rain_mean_mm": 8.0,
    "background_dry_spell_prob": 0.15, "dry_spell_len_days": 20,
    "drought_driven_share_of_failures": 0.60, "drought_lead_days": 30,
    # calibration rules (detector side)
    "t_low_quantile": 0.95, "t_high_multiplier": 2.0, "weather_threshold_quantile": 0.90,
    # decided BEFORE running
    "acceptable_false_proceed_rate": 0.05,
    "sweep_noise_sd": [0.03, 0.05, 0.08, 0.12, 0.16],
    "sweep_cloud_loss": [0.40, 0.60, 0.80, 0.90],
}


def _find(assessments, verifier, key):
    for a in assessments:
        if a.verifier == verifier and key in a.details:
            return a.details[key]
    return None


def calibrate(sim):
    rng = np.random.default_rng([sim["master_seed"], 1])
    ds, ss = [], []
    for _ in range(sim["calibration_n_healthy"]):
        claim, ev = simulate_field("healthy", rng, sim, sim["ndvi_noise_sd"], sim["cloud_loss"])
        res = verify(claim, ev, load_config())
        d = _find(res.assessments, "vegetation_curve", "divergence_rmse")
        s = _find(res.assessments, "weather_dry_spell", "longest_dry_run_days")
        if d is not None:
            ds.append(d)
        if s is not None:
            ss.append(s)
    t_low = float(np.quantile(ds, sim["t_low_quantile"]))
    return {
        "t_low": round(t_low, 4),
        "t_high": round(t_low * sim["t_high_multiplier"], 4),
        "dry_spell_threshold_days": float(np.quantile(ss, sim["weather_threshold_quantile"])),
    }


def pipeline_config(th):
    return load_config(overrides={
        "vegetation": {"t_low": th["t_low"], "t_high": th["t_high"]},
        "weather": {"dry_spell_threshold_days": th["dry_spell_threshold_days"]},
    })


def auc(fail_scores, healthy_scores):
    h = np.sort(np.asarray(healthy_scores, dtype=float))
    f = np.asarray(fail_scores, dtype=float)
    less = np.searchsorted(h, f, side="left")
    leq = np.searchsorted(h, f, side="right")
    return float(np.mean((less + 0.5 * (leq - less)) / h.size))


def run_condition(sim, cfg, n, noise_sd, cloud_loss, rng, want_auc=False):
    verdicts = {m: {sc: [] for sc in SCENARIOS} for m in MODES}
    d_scores = {sc: [] for sc in SCENARIOS}
    s_scores = {sc: [] for sc in SCENARIOS}
    for sc in SCENARIOS:
        for _ in range(n):
            claim, (ndvi, rain) = simulate_field(sc, rng, sim, noise_sd, cloud_loss)
            sat = verify(claim, [ndvi], cfg)
            comb = verify(claim, [ndvi, rain], cfg)
            verdicts["satellite"][sc].append(sat.verdict.value)
            verdicts["combined"][sc].append(comb.verdict.value)
            if want_auc:
                d = _find(comb.assessments, "vegetation_curve", "divergence_rmse")
                s = _find(comb.assessments, "weather_dry_spell", "longest_dry_run_days")
                if d is not None:
                    d_scores[sc].append(d)
                if s is not None:
                    s_scores[sc].append(s)

    out = {"modes": {}}
    for mode in MODES:
        table = {sc: {v: verdicts[mode][sc].count(v) / n for v in VERDICTS} for sc in SCENARIOS}
        fp = {sc: table[sc]["Supported"] for sc in FAILURES}
        out["modes"][mode] = {
            "verdict_rates": table,
            "false_proceed_rate_pooled": float(np.mean(list(fp.values()))),
            "false_proceed_rate_by_scenario": fp,
            "false_stop_rate_healthy": table["healthy"]["Conflicted"],
            "healthy_supported_rate": table["healthy"]["Supported"],
            "healthy_underdetermined_rate": table["healthy"]["Underdetermined"],
            "failure_underdetermined_rate_pooled": float(
                np.mean([table[sc]["Underdetermined"] for sc in FAILURES])),
        }
    if want_auc:
        out["auc_vs_healthy"] = {
            "satellite_divergence_D (fields with enough clear observations)": {
                sc: auc(d_scores[sc], d_scores["healthy"]) for sc in FAILURES},
            "weather_dry_spell_S": {sc: auc(s_scores[sc], s_scores["healthy"]) for sc in FAILURES},
        }
    return out


def run_all(sim, quick=False):
    sim = copy.deepcopy(sim)
    if quick:
        sim.update(n_per_scenario=200, n_per_scenario_sweep=60, calibration_n_healthy=500)
    th = calibrate(sim)
    cfg = pipeline_config(th)
    baseline = run_condition(sim, cfg, sim["n_per_scenario"], sim["ndvi_noise_sd"], sim["cloud_loss"],
                             np.random.default_rng([sim["master_seed"], 2]), want_auc=True)
    sweep = []
    for i, noise in enumerate(sim["sweep_noise_sd"]):
        for j, cloud in enumerate(sim["sweep_cloud_loss"]):
            r = run_condition(sim, cfg, sim["n_per_scenario_sweep"], noise, cloud,
                              np.random.default_rng([sim["master_seed"], 3, i, j]))
            row = {"ndvi_noise_sd": noise, "cloud_loss": cloud}
            for mode in MODES:
                m = r["modes"][mode]
                row[mode] = {k: m[k] for k in ("false_proceed_rate_pooled", "false_stop_rate_healthy",
                                               "healthy_supported_rate", "healthy_underdetermined_rate")}
            row["combined"]["breaches_false_proceed_limit"] = bool(
                row["combined"]["false_proceed_rate_pooled"] > sim["acceptable_false_proceed_rate"])
            sweep.append(row)
    return {
        "note": "SYNTHETIC LOGIC CHECK - not field evidence. Real crop-field benchmark: not yet run.",
        "simulation_parameters": sim,
        "thresholds_from_calibration_set": th,
        "baseline": baseline,
        "stress_sweep_thresholds_held_fixed": sweep,
    }


def pct(x):
    return f"{100 * x:.1f}%"


def to_markdown(res):
    sim, th, b = res["simulation_parameters"], res["thresholds_from_calibration_set"], res["baseline"]
    L = ["### Synthetic logic check (not field evidence)\n"]
    L.append(f"Baseline: {sim['revisit_days']}-day revisit, {pct(sim['cloud_loss'])} cloud loss, NDVI noise sd "
             f"{sim['ndvi_noise_sd']}, {sim['n_per_scenario']} simulated fields per scenario, seed "
             f"{sim['master_seed']}. Thresholds from a separate healthy-only calibration set: divergence < "
             f"{th['t_low']} Supported, > {th['t_high']} Conflicted; dry spell > "
             f"{th['dry_spell_threshold_days']:.0f} days counts as weather stress.\n")
    L.append("**Verdicts by scenario, combined evidence (NDVI + weather)**\n")
    L += ["| Scenario | Supported | Conflicted | Underdetermined |", "|---|---|---|---|"]
    for sc in SCENARIOS:
        r = b["modes"]["combined"]["verdict_rates"][sc]
        L.append(f"| {sc} | {pct(r['Supported'])} | {pct(r['Conflicted'])} | {pct(r['Underdetermined'])} |")
    L.append("\n**Evidence modes compared (same simulated fields)**\n")
    L += ["| Mode | False-proceed (failures judged Supported, pooled) | False-stop (healthy judged Conflicted) "
          "| Healthy judged Supported | Failures left Underdetermined |", "|---|---|---|---|---|"]
    for mode in MODES:
        m = b["modes"][mode]
        L.append(f"| {mode} | {pct(m['false_proceed_rate_pooled'])} | {pct(m['false_stop_rate_healthy'])} | "
                 f"{pct(m['healthy_supported_rate'])} | {pct(m['failure_underdetermined_rate_pooled'])} |")
    fp = b["modes"]["combined"]["false_proceed_rate_pooled"]
    L.append(f"\nPre-set limit: false-proceed <= {pct(sim['acceptable_false_proceed_rate'])} "
             f"(combined: {pct(fp)}; {'met' if fp <= sim['acceptable_false_proceed_rate'] else 'NOT met'}).\n")
    L += ["**False-proceed by failure scenario (combined)**\n", "| Scenario | False-proceed |", "|---|---|"]
    for sc in FAILURES:
        L.append(f"| {sc} | {pct(b['modes']['combined']['false_proceed_rate_by_scenario'][sc])} |")
    L.append("\n**AUC of the continuous score, failure vs healthy (secondary metric)**\n")
    keys = list(b["auc_vs_healthy"])
    L += ["| Scenario | Satellite divergence | Weather dry-spell |", "|---|---|---|"]
    for sc in FAILURES:
        L.append(f"| {sc} | {b['auc_vs_healthy'][keys[0]][sc]:.3f} | {b['auc_vs_healthy'][keys[1]][sc]:.3f} |")
    clouds = sim["sweep_cloud_loss"]
    for title, fn in (
        ("**Stress sweep (thresholds held fixed), combined: false-proceed rate**",
         lambda r: pct(r["combined"]["false_proceed_rate_pooled"]) +
         (" (!)" if r["combined"]["breaches_false_proceed_limit"] else "")),
        ("**Stress sweep, combined: healthy fields still judged Supported**",
         lambda r: pct(r["combined"]["healthy_supported_rate"])),
    ):
        L.append("\n" + title + "\n")
        L.append("| NDVI noise sd \\ cloud loss | " + " | ".join(pct(c) for c in clouds) + " |")
        L.append("|---|" + "---|" * len(clouds))
        for noise in sim["sweep_noise_sd"]:
            cells = []
            for cloud in clouds:
                row = next(r for r in res["stress_sweep_thresholds_held_fixed"]
                           if r["ndvi_noise_sd"] == noise and r["cloud_loss"] == cloud)
                cells.append(fn(row))
            L.append(f"| {noise} | " + " | ".join(cells) + " |")
    L.append("\n(!) = exceeds the pre-set false-proceed limit.\n")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="validation/results")
    ap.add_argument("--quick", action="store_true", help="small smoke test; do not report these numbers")
    args = ap.parse_args()
    res = run_all(SIM, quick=args.quick)
    os.makedirs(args.out, exist_ok=True)
    stem = "synthetic_quick" if args.quick else "synthetic"
    payload = json.dumps(res, indent=2, sort_keys=True)
    with open(os.path.join(args.out, f"{stem}_results.json"), "w") as fh:
        fh.write(payload)
    md = to_markdown(res)
    with open(os.path.join(args.out, f"{stem}_results.md"), "w") as fh:
        fh.write(md)
    print(md)
    print(f"\nresults hash: {hashlib.sha256(payload.encode()).hexdigest()[:16]} (same numpy version => same hash)")


if __name__ == "__main__":
    main()
