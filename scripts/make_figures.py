"""Regenerate every README figure from the repo's own code and results.

    pip install -e ".[viz]"
    python scripts/make_figures.py

Data shown is SYNTHETIC (simulated fields and the synthetic example files). Every figure says so.
"""
import json
import os
import sys

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "validation")]

from phystate import Claim, verify, verify_from_specs  # noqa: E402
from phystate.adapters import build_adapter  # noqa: E402
from phystate.config import load_config  # noqa: E402
from phystate.verifiers.vegetation import expected_curve  # noqa: E402
from run_synthetic import SIM, pipeline_config  # noqa: E402
from synthetic_generator import SCENARIOS, simulate_field  # noqa: E402

OUT = os.path.join(ROOT, "docs", "figures")
os.makedirs(OUT, exist_ok=True)
RES = json.load(open(os.path.join(ROOT, "validation", "results", "synthetic_results.json")))

GREEN, AMBER, RED = "#2E7D32", "#F2A900", "#C62828"
BLUE, GREY, INK, PALE = "#1565C0", "#8A94A0", "#1F2933", "#F4F6F8"
VCOL = {"Supported": GREEN, "Underdetermined": AMBER, "Conflicted": RED}
LABEL = {"healthy": "Healthy\n(claim is true)", "never_planted": "Never planted",
         "failed_midseason": "Failed mid-season", "misreported_planting_date": "Planting date\nmisreported",
         "undersized_plot": "Plot smaller\nthan claimed"}
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#B8C0C8", "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK})


def synthetic_tag(ax_or_fig, x=0.995, y=0.005):
    t = ax_or_fig.text(x, y, "SYNTHETIC DATA", ha="right", va="bottom", fontsize=7.5, color=GREY, style="italic")
    return t


def chip(ax, x, y, text, color, w=0.2, h=0.5, fs=10):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.12",
                                fc=color, ec="none", transform=ax.transAxes))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color="white", fontsize=fs,
            fontweight="bold", transform=ax.transAxes)


# ---------------------------------------------------------------- banner
def banner():
    fig, ax = plt.subplots(figsize=(12, 3.2))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    fig.patch.set_facecolor("#10231A")
    ax.text(0.04, 0.66, "PhyState", fontsize=44, fontweight="bold", color="white", va="center")
    ax.text(0.045, 0.33, "Check the claim before the money moves.", fontsize=15, color="#CFE8D5", va="center")
    ax.text(0.045, 0.17, "Independent evidence from satellites, weather,", fontsize=10.5, color="#9DB8A5", va="center")
    ax.text(0.045, 0.06, "sensors, drones and company records.", fontsize=10.5, color="#9DB8A5", va="center")
    for i, (t, c) in enumerate([("Supported  →  proceed", GREEN), ("Underdetermined  →  ask a person", AMBER),
                                ("Conflicted  →  stop and investigate", RED)]):
        ax.add_patch(FancyBboxPatch((0.64, 0.68 - i * 0.26), 0.34, 0.19,
                                    boxstyle="round,pad=0.005,rounding_size=0.04", fc=c, ec="none"))
        ax.text(0.81, 0.775 - i * 0.26, t, ha="center", va="center", color="white", fontsize=11, fontweight="bold")
    fig.savefig(os.path.join(OUT, "banner.png"), dpi=170, facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


# ---------------------------------------------------------------- scenarios
def scenarios():
    th = RES["thresholds_from_calibration_set"]
    cfg = pipeline_config(th)
    modal = {sc: max(RES["baseline"]["modes"]["combined"]["verdict_rates"][sc].items(), key=lambda kv: kv[1])[0]
             for sc in SCENARIOS}
    fig, axes = plt.subplots(1, 5, figsize=(17, 4.2), sharey=True)
    grid = np.arange(-20, 170)
    for ax, sc in zip(axes, SCENARIOS):
        for seed in range(5000):   # first field with the scenario's most common verdict and a usable mismatch score
            rng = np.random.default_rng([7, seed])
            claim, ev = simulate_field(sc, rng, SIM, SIM["ndvi_noise_sd"], SIM["cloud_loss"])
            res = verify(claim, ev, cfg)
            v = res.assessments[0].details.get("divergence_rmse")
            if res.verdict.value == modal[sc] and v is not None:
                break
        d = ev[0].days_since(claim.planting_date)
        ax.plot(grid, expected_curve(grid, cfg["vegetation"]), color=GREY, lw=2, label="expected if the claim is true")
        ax.scatter(d, ev[0].values, s=26, color=BLUE, zorder=3, label="satellite observations (clear days)")
        ax.set_title(LABEL[sc], fontsize=11, fontweight="bold", pad=26)
        ax.text(0.5, 1.02, f"verdict: {res.verdict.value}", transform=ax.transAxes, ha="center", va="bottom",
                color="white", fontsize=9.5, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.3", fc=VCOL[res.verdict.value], ec="none"))
        if res.verdict.value == "Supported":
            note = "close to the expected curve"
        elif res.verdict.value == "Underdetermined":
            note = "in the grey zone: ask a person"
        elif v > th["t_high"]:
            note = "far from the expected curve"
        else:
            note = "grey zone + long dry spell\nin the weather data"
        ax.text(0.03, 0.20, f"mismatch score {v:.2f}", transform=ax.transAxes, fontsize=8.5, color=INK, fontweight="bold")
        ax.text(0.03, 0.05, note, transform=ax.transAxes, fontsize=8.2, color=INK, va="bottom")
        ax.set_xlabel("days since claimed planting date", fontsize=9)
        ax.set_ylim(-0.05, 1.0)
    axes[0].set_ylabel("greenness (NDVI)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.07))
    fig.suptitle("The same test applied to five simulated fields: does the evidence look like a crop planted on the claimed date?",
                 fontsize=12, y=1.12)
    synthetic_tag(fig, y=-0.07)
    fig.savefig(os.path.join(OUT, "fig1_scenarios.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- evidence board
def evidence_board():
    ex = os.path.join(ROOT, "examples")
    specs = json.load(open(os.path.join(ex, "sources.json")))["sources"]
    cfg = load_config(os.path.join(ex, "config_with_rules.json"))
    cols = [("F-001", "Field F-001: claims a crop planted 5 May"), ("F-002", "Field F-002: claims the same")]
    fig, axes = plt.subplots(5, 2, figsize=(12.5, 11), gridspec_kw={"height_ratios": [0.55, 2.2, 1.1, 1.1, 0.8]})
    grid = np.arange(-35, 160)
    for j, (fid, title) in enumerate(cols):
        claim = Claim.from_dict(json.load(open(os.path.join(ex, f"claim_{fid}.json"))))
        res = verify_from_specs(claim, specs, cfg, base_dir=ex)
        evs = []
        for s in specs:
            evs += build_adapter(s, ex).load(claim)
        evs = [e.up_to(claim.as_of) for e in evs]
        pick = lambda var, kind=None: [e for e in evs if e.variable == var and (kind is None or e.kind.value == kind)]

        a = axes[0, j]; a.axis("off")
        a.text(0.0, 0.8, title, fontsize=12.5, fontweight="bold", transform=a.transAxes, va="center")
        a.text(0.0, 0.1, res.verdict.value.upper(), transform=a.transAxes, color="white", fontsize=12,
               fontweight="bold", va="center", ha="left",
               bbox=dict(boxstyle="round,pad=0.45", fc=VCOL[res.verdict.value], ec="none"))

        a = axes[1, j]
        a.plot(grid, expected_curve(grid, cfg["vegetation"]), color=GREY, lw=2, label="expected if the claim is true")
        for e in pick("ndvi", "satellite_optical"):
            a.scatter(e.days_since(claim.planting_date), e.values, s=30, color=BLUE, zorder=3, label="satellite")
        for e in pick("ndvi", "drone"):
            a.scatter(e.days_since(claim.planting_date), e.values, s=70, marker="D", color="#6A1B9A", zorder=4, label="drone flights")
        a.set_ylabel("greenness (NDVI)" if j == 0 else ""); a.set_ylim(-0.05, 1.0)
        a.axvline(0, color=GREY, ls=":", lw=1); a.text(1, 0.93, "claimed planting", fontsize=8, color=GREY)
        if j == 0:
            a.legend(loc="lower right", fontsize=8, frameon=False)

        a = axes[2, j]
        r = pick("rain_mm")[0]; d = r.days_since(claim.planting_date)
        a.bar(d, r.values, color="#4FA3D9", width=1.0)
        a.set_ylabel("rain (mm/day)" if j == 0 else ""); a.set_xlim(-35, 160)

        a = axes[3, j]
        s_ = pick("soil_moisture_vwc")[0]
        a.plot(s_.days_since(claim.planting_date), s_.values, color="#8D6E63", lw=1.6)
        a.set_ylabel("soil moisture" if j == 0 else ""); a.set_xlim(-35, 160)

        a = axes[4, j]; a.set_xlim(-35, 160); a.set_ylim(0, 1); a.set_yticks([])
        buys = pick("seed_purchased_kg")
        if buys:
            dd = buys[0].days_since(claim.planting_date)
            a.vlines(dd, 0, 0.8, color=GREEN, lw=3)
            a.text(dd[0] + 3, 0.45, f"seed purchase {buys[0].values[0]:.0f} kg recorded", fontsize=9, va="center")
        else:
            a.text(-30, 0.45, "no seed purchase on record", fontsize=9, va="center", color=GREY, style="italic")
        a.set_xlabel("days since claimed planting date")
        a.set_ylabel("company\nrecords" if j == 0 else "", rotation=0, ha="right", va="center")
        for k in (1, 2, 3):
            axes[k, j].set_xlabel("")
    fig.suptitle("One claim, five kinds of evidence. PhyState lists what it used and explains its verdict.",
                 fontsize=13.5, y=0.995)
    synthetic_tag(fig, y=0.002)
    fig.tight_layout(rect=[0, 0.01, 1, 0.975])
    fig.savefig(os.path.join(OUT, "fig2_evidence_board.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- verdict bars
def verdict_bars():
    rates = RES["baseline"]["modes"]["combined"]["verdict_rates"]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    order = list(reversed(SCENARIOS))
    left = np.zeros(len(order))
    for v in ["Supported", "Underdetermined", "Conflicted"]:
        vals = np.array([rates[sc][v] * 100 for sc in order])
        ax.barh([LABEL[sc].replace("\n", " ") for sc in order], vals, left=left, color=VCOL[v], label=v, height=0.62)
        for i, (x0, w) in enumerate(zip(left, vals)):
            if w >= 6:
                ax.text(x0 + w / 2, i, f"{w:.0f}%", ha="center", va="center", color="white", fontsize=9.5, fontweight="bold")
        left += vals
    ax.set_xlim(0, 100); ax.set_xlabel("share of 1,000 simulated fields (%)")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13), frameon=False)
    fp = RES["baseline"]["modes"]["combined"]["false_proceed_rate_pooled"] * 100
    ax.set_title(f"What PhyState decides for each kind of field   (failures wrongly accepted: {fp:.1f}% overall)",
                 fontsize=11.5, pad=34)
    synthetic_tag(fig, y=0.0)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig3_verdicts.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- stress heatmaps
def stress():
    sim = RES["simulation_parameters"]
    noises, clouds = sim["sweep_noise_sd"], sim["sweep_cloud_loss"]
    sweep = RES["stress_sweep_thresholds_held_fixed"]
    get = lambda key: np.array([[next(r for r in sweep if r["ndvi_noise_sd"] == n and r["cloud_loss"] == c)["combined"][key]
                                 for c in clouds] for n in noises]) * 100
    fp, ok = get("false_proceed_rate_pooled"), get("healthy_supported_rate")
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.6))
    for ax, data, title, cmap, vmax in [
        (axes[0], fp, "Failures wrongly accepted (lower is safer)", "Reds", 8),
        (axes[1], ok, "Good fields still accepted (higher is more useful)", "Greens", 100)]:
        im = ax.imshow(data, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
        ax.set_xticks(range(len(clouds)), [f"{c * 100:.0f}%" for c in clouds])
        ax.set_yticks(range(len(noises)), [f"{n}" for n in noises])
        ax.set_xlabel("share of satellite passes lost to cloud"); ax.set_ylabel("measurement noise (NDVI sd)")
        ax.set_title(title, fontsize=11)
        for (i, k), v in np.ndenumerate(data):
            ax.text(k, i, f"{v:.0f}%" if ax is axes[1] else f"{v:.1f}%", ha="center", va="center", fontsize=9,
                    color="white" if v > vmax * 0.6 else INK)
        for sp in ax.spines.values():
            sp.set_visible(False)
    fig.suptitle("As evidence gets worse PhyState does not get reckless: it stops accepting claims and asks a person",
                 fontsize=12.5, y=1.02)
    synthetic_tag(fig, y=-0.02)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig4_stress.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    banner(); scenarios(); evidence_board(); verdict_bars(); stress()
    print("figures written to", OUT)
