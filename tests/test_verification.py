import numpy as np
import pytest

from phystate import Assessment, Claim, Evidence, SourceKind, Status, Verdict, verify
from phystate.config import load_config
from phystate.fusion import fuse
from phystate.verifiers.vegetation import expected_curve
from phystate.verifiers.rules import validate_rule

from datetime import date, timedelta

PLANT = date(2025, 5, 1)
CFG = load_config()
V = CFG["vegetation"]


def claim(as_of=date(2025, 10, 15)):
    return Claim("c", "F", PLANT, as_of=as_of)


def ndvi_series(fn, step=5, start=-20, end=170, noise=0.0, seed=0, kind=SourceKind.SATELLITE_OPTICAL, sid="opt"):
    rng = np.random.default_rng(seed)
    days = np.arange(start, end, step)
    vals = np.array([fn(d) for d in days]) + rng.normal(0, noise, days.size)
    return Evidence(sid, kind, "ndvi", [np.datetime64(PLANT + timedelta(int(d)), "D") for d in days], vals)


def healthy(d):
    return float(expected_curve(d, V))


def A(role, status, reason=None):
    return Assessment("t", role, status, f"{role}-{status.value}", [], {"reason": reason} if reason else {})


# ---- vegetation verifier -------------------------------------------------
def test_healthy_series_is_supported():
    r = verify(claim(), [ndvi_series(healthy, noise=0.03)], CFG)
    assert r.verdict == Verdict.SUPPORTED


def test_never_planted_is_conflicted():
    r = verify(claim(), [ndvi_series(lambda d: 0.2, noise=0.03)], CFG)
    assert r.verdict == Verdict.CONFLICTED


def test_shifted_planting_date_is_flagged():
    r = verify(claim(), [ndvi_series(lambda d: healthy(d - 35), noise=0.03)], CFG)
    assert r.verdict in (Verdict.CONFLICTED, Verdict.UNDETERMINED)
    assert r.verdict != Verdict.SUPPORTED


def test_too_few_observations_is_underdetermined_never_supported():
    r = verify(claim(), [ndvi_series(healthy, step=60)], CFG)
    assert r.verdict == Verdict.UNDETERMINED


def test_decision_date_hides_future_evidence():
    ev = ndvi_series(lambda d: 0.2 if d < 100 else 0.9)  # flips late
    early = verify(Claim("c", "F", PLANT, as_of=PLANT + timedelta(10)), [ev], CFG)
    assert early.verdict == Verdict.UNDETERMINED          # too early to say
    assert any("ignored" in w for w in early.warnings)


def test_no_evidence_is_underdetermined_with_warning():
    r = verify(claim(), [], CFG)
    assert r.verdict == Verdict.UNDETERMINED and any("no evidence" in w for w in r.warnings)


def test_drone_source_is_used_like_satellite():
    ev = ndvi_series(healthy, step=20, noise=0.02, kind=SourceKind.DRONE, sid="drone")
    r = verify(claim(), [ev], CFG)
    assert r.verdict == Verdict.SUPPORTED and r.assessments[0].source_ids == ["drone"]


def test_primary_sources_that_disagree_give_conflicted_and_say_so():
    good = ndvi_series(healthy, noise=0.03, sid="good")
    bad = ndvi_series(lambda d: 0.2, noise=0.03, sid="bad", kind=SourceKind.DRONE)
    r = verify(claim(), [good, bad], CFG)
    assert r.verdict == Verdict.CONFLICTED and any("disagree" in x for x in r.reasons)


# ---- weather (secondary) ---------------------------------------------------
def rain(dry_from=None, dry_to=None):
    days = range(0, 175)
    vals = [0.0 if (dry_from is not None and dry_from <= d <= dry_to) else 5.0 for d in days]
    return Evidence("wx", SourceKind.WEATHER, "rain_mm",
                    [np.datetime64(PLANT + timedelta(d), "D") for d in days], vals)


def test_weather_alone_cannot_decide():
    r = verify(claim(), [rain(70, 110)], CFG)
    assert r.verdict == Verdict.UNDETERMINED


def test_dry_spell_resolves_ambiguous_ndvi_to_conflicted():
    for amp in np.linspace(0.45, 0.2, 14):  # find an ambiguous-divergence series
        ev = ndvi_series(lambda d, a=amp: 0.2 + a * (healthy(d) - 0.2) / 0.62)
        veg = verify(claim(), [ev], CFG)
        if veg.assessments[0].details.get("reason") == "ambiguous":
            assert veg.verdict == Verdict.UNDETERMINED
            comb = verify(claim(), [ev, rain(70, 110)], CFG)
            assert comb.verdict == Verdict.CONFLICTED
            calm = verify(claim(), [ev, rain()], CFG)          # no dry spell: weather must not change the verdict
            assert calm.verdict == Verdict.UNDETERMINED
            return
    pytest.fail("could not construct an ambiguous series")


# ---- rules -------------------------------------------------------------------
def test_rule_on_iot_variable_is_evaluated_and_reported():
    sensor = Evidence("probe", SourceKind.IOT_SENSOR, "soil_moisture_vwc",
                      [np.datetime64(PLANT + timedelta(d), "D") for d in range(30, 120)], np.full(90, 0.2))
    cfg = load_config(overrides={"rules": [{"id": "r1", "variable": "soil_moisture_vwc", "window_days": [30, 120],
                                            "stat": "mean", "op": ">=", "value": 0.1}]})
    r = verify(claim(), [ndvi_series(healthy, noise=0.03), sensor], cfg)
    rule = [a for a in r.assessments if a.verifier == "rule:r1"][0]
    assert rule.status == Status.SUPPORTS and r.verdict == Verdict.SUPPORTED


def test_invalid_rule_is_rejected():
    with pytest.raises(ValueError):
        validate_rule({"id": "x", "variable": "v", "window_days": [0, 1], "stat": "median", "op": ">", "value": 1})


# ---- fusion rules, tested directly -----------------------------------------
def test_fusion_table():
    P, S = "primary", "secondary"
    cases = [
        ([], Verdict.UNDETERMINED),
        ([A(S, Status.CONTRADICTS)], Verdict.UNDETERMINED),
        ([A(P, Status.SUPPORTS)], Verdict.SUPPORTED),
        ([A(P, Status.SUPPORTS), A(S, Status.CONTRADICTS)], Verdict.SUPPORTED),
        ([A(P, Status.CONTRADICTS)], Verdict.CONFLICTED),
        ([A(P, Status.CONTRADICTS), A(P, Status.SUPPORTS)], Verdict.CONFLICTED),
        ([A(P, Status.INCONCLUSIVE, "coverage"), A(S, Status.CONTRADICTS)], Verdict.UNDETERMINED),
        ([A(P, Status.INCONCLUSIVE, "ambiguous")], Verdict.UNDETERMINED),
        ([A(P, Status.INCONCLUSIVE, "ambiguous"), A(S, Status.CONTRADICTS)], Verdict.CONFLICTED),
    ]
    for assessments, expected in cases:
        assert fuse(assessments)[0] == expected, assessments


def test_result_serialises_to_json():
    import json
    r = verify(claim(), [ndvi_series(healthy, noise=0.03)], CFG)
    d = json.loads(json.dumps(r.to_dict()))
    assert d["verdict"] == "Supported" and d["evidence_used"] and d["config_digest"]
