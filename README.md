# PhyState pipeline

A verification layer for claims about physical assets. An AI agent (or a person) submits a claim, for example *"this field was planted on 5 May"*. PhyState checks it against independent evidence from several sources and returns one of three verdicts **before** the decision to move money is made:

| Verdict | Meaning |
|---|---|
| **Supported** | evidence is consistent with the claim: proceed |
| **Conflicted** | evidence contradicts the claim: stop and investigate |
| **Underdetermined** | evidence is not clear enough: send to a person |

Every result lists the evidence used, each verifier's judgement, the reasons for the verdict, warnings, and a digest of the configuration, so a verdict can be audited.

> ## Status: v0.1 MVP scaffold
> - Runs end to end on **file-based evidence** (CSV, TSV, JSON, JSONL) from several source types.
> - Validated **only on synthetic data** (see [Validation](#validation)). **No real crop-field benchmark has been run.**
> - Default thresholds come from a synthetic calibration. **Recalibrate on labelled fields** before relying on verdicts.
> - No live data connectors yet (see [What works and what does not](#what-works-and-what-does-not)).
> - Not production software. Do not use verdicts to move real money.

This repository is separate from [`vegformer-maasai-mara`](https://github.com/Bmaina/vegformer-maasai-mara) (a Sentinel-1/2 time-series encoder for Maasai Mara). The two are not integrated.

## How it works

```
 sources (files today; APIs later)          claim
   │                                          │
   ▼                                          ▼
 adapters  ──►  Evidence (daily series)  ──►  verifiers  ──►  Assessments  ──►  fusion  ──►  AssuranceResult
 (tabular)      source, kind, variable        vegetation curve   (primary /                    verdict + reasons
                                              weather dry spell   secondary)                   + audit trail
                                              user rules
```

- **Adapters** turn any source into normalised daily `Evidence`. One tabular adapter covers satellite index exports, weather records, IoT sensor logs, drone flight summaries and enterprise records; they differ only in column names, source kind and aggregation.
- **Verifiers** judge the claim from the evidence. *Primary* verifiers can confirm a claim; *secondary* ones can only add contradiction.
  - `vegetation_curve` (primary): does an NDVI/EVI-like series, from satellite or drone, follow the expected crop curve for the claimed planting date?
  - `weather_dry_spell` (secondary): is there a long dry spell in the growth window?
  - `rule:*` (primary or secondary): your own threshold rules on any variable from any source. Rules are yours; this project does not validate them.
- **Fusion** is deliberately simple (see `phystate/fusion.py`):
  1. no primary evidence → Underdetermined (secondary evidence alone cannot decide)
  2. any primary contradicts → Conflicted (disagreement between sources is stated)
  3. else any primary supports → Supported
  4. else, if a primary is *ambiguous* and a secondary contradicts → Conflicted; otherwise Underdetermined
- A claim carries a **decision date** (`as_of`). Evidence dated after it is ignored, so the verdict reflects what was knowable when the decision was made.

## Quickstart

```bash
pip install -e ".[dev]"
python -m pytest -q

phystate verify \
  --claim examples/claim_F-001.json \
  --sources examples/sources.json \
  --config examples/config_with_rules.json
```

The examples use **synthetic** data for two fields: `F-001` (planted as claimed → Supported) and `F-002` (claimed but never planted → Conflicted), each with five source types: satellite optical (CSV), weather (JSON), IoT soil sensors (JSONL, hourly aggregated to daily), drone flights (TSV, day/month/year dates) and enterprise records (JSON).

Python use:

```python
from phystate import Claim, verify_from_specs
import json

claim = Claim.from_dict(json.load(open("examples/claim_F-001.json")))
specs = json.load(open("examples/sources.json"))["sources"]
result = verify_from_specs(claim, specs, base_dir="examples")
print(result.verdict, result.reasons)
```

## What works and what does not

| | Status |
|---|---|
| CSV, TSV, JSON (list or `{"records": [...]}`), JSONL | works, tested |
| Wide and long table layouts, custom date formats, quality filters, per-variable aggregation | works, tested |
| Sources: satellite optical index, weather, IoT sensor, drone index, enterprise records | works through the tabular adapter (tested on synthetic data) |
| Custom source via a registered adapter | works, tested |
| Raster inputs (GeoTIFF, zonal statistics over the claim geometry) | **not implemented** |
| Parquet, Excel | **not implemented** |
| Live connectors (Sentinel Hub / GEE / STAC, weather APIs, IoT brokers) | **not implemented** |
| SAR (`satellite_sar`) verifier | **not implemented** (the source kind exists; no verifier reads it) |
| Claim geometry | carried in the claim, **not used yet** |
| Claim types other than "crop planted on date X" | **not implemented** |

## Adding a source

```python
from phystate.adapters import EvidenceAdapter, register_adapter
from phystate.schema import Evidence, SourceKind

@register_adapter("my_api")
class MyApi(EvidenceAdapter):
    def load(self, claim):
        ...  # fetch for claim.field_id / claim.geometry, return daily series
        return [Evidence("my_api", SourceKind.OTHER, "ndvi", dates, values, units="index")]
```

Reference it in `sources.json` with `{"adapter": "my_api", ...}`. Any variable it returns can feed the vegetation verifier (if named `ndvi`/`evi`), the weather verifier (`rain_mm`), or a rule.

## Rules

Rules put IoT, drone and enterprise data into the verdict without new code:

```json
{"id": "seed_purchase_before_planting", "variable": "seed_purchased_kg", "source_kind": "enterprise",
 "window_days": [-45, 10], "stat": "sum", "op": ">=", "value": 1,
 "on_fail": "contradicts", "role": "secondary"}
```

`window_days` is relative to the claimed planting date. `stat`: mean, min, max, sum, count, last. `on_fail`: `contradicts` or `inconclusive`. Missing records give an *inconclusive* assessment, never a contradiction, because absence of records is not evidence of absence. The rules in `examples/` are illustrative only.

## Validation

> **Synthetic logic check, not field evidence.** `validation/run_synthetic.py` passes simulated fields through the real `phystate.verify()` code path. The data are generated from assumptions the detector shares, so clean separation in easy conditions is expected. It shows the decision logic is coherent and where it degrades. **It says nothing about accuracy on real fields.**

| Test | Status |
|---|---|
| Unit and integration tests (`tests/`) | passing |
| Synthetic logic check (below) | run |
| **Real crop-field benchmark against known outcomes** | **not yet run** |

Setup: 5-day revisit, 60% cloud loss, NDVI noise sd 0.05, 1,000 simulated fields per scenario, seed 20261204. Thresholds were calibrated on a separate healthy-only set, not on test fields. The acceptable false-proceed rate (5%) was fixed before the run.

| Scenario (combined NDVI + weather) | Supported | Conflicted | Underdetermined |
|---|---|---|---|
| healthy | 85.3% | 0.1% | 14.6% |
| never_planted | 0.0% | 90.1% | 9.9% |
| failed_midseason | 9.6% | 56.6% | 33.8% |
| misreported_planting_date | 9.6% | 31.7% | 58.7% |
| undersized_plot | 0.0% | 46.4% | 53.6% |

| Mode | False-proceed (pooled) | False-stop (healthy) | Failures left Underdetermined |
|---|---|---|---|
| NDVI only | 4.8% | 0.0% | 45.3% |
| NDVI + weather | 4.8% | 0.1% | 39.0% |

Reading this honestly:
- The false-proceed rate (4.8% vs a 5% limit) is met only narrowly. It comes from two hard cases: late-season failures and small misreported-date shifts.
- Weather adds a modest gain (fewer failures left undetermined) and does not change the false-proceed rate. That gain depends on a generator assumption (60% of failures are drought-driven). Treat it as a design check.
- Under a stress sweep with thresholds held fixed, worse evidence does not raise false-proceed; the detector moves cases to Underdetermined instead. The cost is utility: at 80% cloud loss, or noise sd ≥ 0.12, it accepts well under half of healthy fields. Full tables: `validation/results/synthetic_results.md`.
- Two sweep cells slightly exceed the 5% limit (5.4%); with 300 fields per scenario each cell has roughly ±1 point of sampling error.

Reproduce: `PYTHONPATH=. python validation/run_synthetic.py` (numpy only; prints a results hash that should match on the same numpy version).

**Limitations of the check:** simulated data only; one corn-like crop curve; independent per-observation cloud loss; hand-chosen scenario parameters; no spatial effects; generator and detector share assumptions.

## Roadmap

1. Real crop-field benchmark with known outcomes (the first milestone); recalibrate thresholds on it.
2. Raster adapter (zonal statistics over the claim geometry) and live connectors.
3. Crop- and region-specific curve profiles instead of one generic shape.
4. More claim types (plot size, crop stage, asset condition) and a SAR verifier.
5. Service wrapper (API) once the verdict logic is validated on real data.

## License

MIT. See `LICENSE`.
