<p align="center"><img src="docs/figures/banner.png" alt="PhyState: check the claim before the money moves" width="100%"></p>

<p align="center">
  <img alt="status" src="https://img.shields.io/badge/status-v0.1%20MVP%20scaffold-orange">
  <img alt="validation" src="https://img.shields.io/badge/validation-synthetic%20only-lightgrey">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-green">
</p>

**PhyState** is a verification layer for claims about things in the physical world. When an AI agent, or a person, is about to act on a claim such as *"a crop was planted on this field on 5 May"*, PhyState checks the claim against independent evidence and answers one question first: **can the claim be trusted yet?**

> ### Status: v0.1 MVP scaffold
> - Runs end to end on **file-based evidence** (CSV, TSV, JSON, JSONL) from several kinds of source.
> - Validated **only on synthetic data** (see [Validation](#validation)). **No real crop-field benchmark has been run.**
> - Default thresholds come from a synthetic calibration. **Recalibrate on labelled fields** before relying on verdicts.
> - A Google Earth Engine adapter and Colab notebook are **written but not yet run against live Earth Engine** (see [Google Earth Engine](#run-it-on-google-earth-engine)).
> - Not production software. Do not use verdicts to move real money.

---

## PhyState in plain English

Imagine a lender whose software is about to release a loan payment because someone has reported: *"the maize on field 12 is growing well."*

The software cannot walk the field. It cannot see it. It is simply trusting the report. Today the only real check is an expensive site visit, or nothing at all.

PhyState is the check in the middle. It takes the claim, gathers evidence that does not come from the person making the claim (satellite images, weather records, field sensors, drone flights, company records), and asks: *does this evidence look like what the claim says it should look like?* Then it answers with one of three verdicts and explains why.

| Verdict | In plain words | What happens next |
|---|---|---|
| **Supported** | The evidence matches the claim. | Proceed. |
| **Underdetermined** | The evidence is too thin or unclear to say. | Ask a person to look. |
| **Conflicted** | The evidence contradicts the claim. | Stop and investigate. |

The middle verdict is the important one. A system that always answers *yes* or *no* is guessing when evidence is poor. PhyState is built to say **"I can't tell"** and hand the case to a person, rather than fake confidence.

### A worked example

Two fields both claim a crop was planted on 5 May. Same claim, same kinds of evidence, different truth:

<p align="center"><img src="docs/figures/fig2_evidence_board.png" alt="Evidence board for two fields: one Supported, one Conflicted" width="85%"></p>

*Synthetic example data (`examples/`).* In the top row, the grey line is how greenness should rise and fall if a crop really was planted on the claimed date. Field F-001's satellite and drone readings follow it, so it is **Supported**. Field F-002 stays flat and low: nothing grew, so it is **Conflicted**. The other rows (rainfall, soil sensor, company records) are loaded, checked by rules and listed in the audit trail. In these two examples the verdict is decided by the satellite and drone evidence.

---

## How it works

```mermaid
flowchart LR
    C[Claim: planted on this date, decision date] --> V
    subgraph Sources
      S1[Satellite imagery]
      S2[Weather]
      S3[IoT sensors]
      S4[Drone surveys]
      S5[Company records]
    end
    S1 --> AD[Adapters: normalise everything to daily series]
    S2 --> AD
    S3 --> AD
    S4 --> AD
    S5 --> AD
    AD --> V[Verifiers: judge the claim from the evidence]
    V --> F[Fusion rules]
    F --> R[Verdict plus reasons plus audit trail]
```

1. **A claim comes in.** It names the field, the planting date being claimed, and a *decision date*. Evidence dated after the decision date is ignored, so the verdict reflects what was knowable when the decision was made.
2. **Adapters load the evidence.** Each source has a different shape (a spreadsheet export, a JSON feed, a sensor log). Adapters turn all of them into the same simple thing: a daily series for one variable.
3. **Verifiers judge the claim.** *Main* verifiers can confirm a claim; *supporting* verifiers can only add a warning sign.
   - **Vegetation curve (main).** Satellite and drone images give a "greenness" score called NDVI: bare soil is about 0.2, a healthy crop at peak about 0.8. A crop planted on a given date follows a predictable rise and fall. The verifier measures how far the observed greenness is from that expected curve (the *mismatch score*).
   - **Weather dry spell (supporting).** A long dry spell in the growth window is consistent with crop failure. It cannot prove a crop was planted, so it can only help resolve unclear cases.
   - **Rules (yours).** Threshold rules on any variable from any source: soil moisture, drone canopy cover, seed purchases, anything.
4. **Fusion decides.** A short, readable set of rules combines the judgements into the verdict (see [Verdict logic](#verdict-logic)).
5. **Every result is auditable.** It lists the evidence used, each verifier's judgement in words, the reasons for the verdict, any warnings, and a digest of the configuration used.

### What makes it different

- **It abstains.** *Underdetermined* is a first-class answer, not an error.
- **It gives a decision, not a dashboard.** One of three answers, with reasons, at the moment of decision.
- **Many sources, one pipeline.** Any evidence that can be turned into a dated series can be used, together or in part, depending on the question.
- **Decision-time honesty.** The `as_of` date stops later evidence leaking into the verdict.
- **Explicit about its limits.** Thresholds, coverage rules and warnings are in every result.

---

## See it decide

The same test applied to five simulated fields. The grey line is the crop curve expected if the claim were true; the blue dots are the satellite readings on days the sky was clear.

<p align="center"><img src="docs/figures/fig1_scenarios.png" alt="Five simulated scenarios and PhyState's verdicts" width="100%"></p>

*Simulated data. Each panel shows one example field, chosen so its verdict is the most common verdict for that scenario in the 1,000-field run.* A mismatch score below 0.13 counts as consistent, above 0.25 as contradictory, and in between is the grey zone where PhyState asks a person. Misreported planting dates and smaller-than-claimed plots often land in that grey zone, which is honest: with sparse, noisy satellite data they are hard to tell from a healthy field.

<p align="center"><img src="docs/figures/fig3_verdicts.png" alt="Verdict shares by scenario" width="85%"></p>

---

## Evidence sources and formats

| Source | What it tells PhyState | How it enters | Status |
|---|---|---|---|
| Satellite optical (Sentinel-2 etc.) | greenness over time | NDVI export (CSV/JSON/...) | **works**, tested on synthetic data |
| Weather | rainfall, dry spells | weather records (CSV/JSON/...) | **works**, tested on synthetic data |
| IoT sensors | soil moisture, temperature, ... | sensor logs, hourly readings aggregated to daily | **works** (through rules), tested on synthetic data |
| Drone surveys | high-resolution greenness | flight summaries (any tabular file) | **works**, tested on synthetic data |
| Enterprise records | purchases, deliveries, inspections | record lists (any tabular file) | **works** (through rules), tested on synthetic data |
| Google Earth Engine (Sentinel-2 NDVI, CHIRPS rainfall) | the same, pulled live | optional adapters | **written, not yet run live** |
| Rasters (GeoTIFF zonal statistics), Parquet, Excel | | | **not implemented** |
| Other live APIs and IoT brokers | | | **not implemented** (write an adapter, see below) |
| SAR (Sentinel-1) | structure, works through cloud | | **not implemented** (source kind exists; no verifier reads it yet) |

File formats today: **CSV, TSV, JSON** (a list, or `{"records": [...]}`) and **JSONL**, with wide or long layouts, custom date formats, quality filters and per-variable aggregation. Anything else needs an adapter.

---

## Quickstart

```bash
git clone https://github.com/<your-username>/phystate-pipeline.git
cd phystate-pipeline
pip install -e ".[dev]"
python -m pytest -q

phystate verify \
  --claim examples/claim_F-001.json \
  --sources examples/sources.json \
  --config examples/config_with_rules.json
```

The result is JSON: the verdict, the reasons, every verifier's assessment, the evidence inventory and warnings. Try `claim_F-002.json` to see a Conflicted result.

In Python:

```python
import json
from phystate import Claim, verify_from_specs

claim = Claim.from_dict(json.load(open("examples/claim_F-001.json")))
specs = json.load(open("examples/sources.json"))["sources"]
result = verify_from_specs(claim, specs, base_dir="examples")
print(result.verdict.value)       # Supported
print(result.reasons)
```

### Use your own data

Describe each source in `sources.json`. The same adapter handles a CSV of satellite NDVI and a JSONL sensor log; only the column names and the source kind change:

```json
{"adapter": "tabular", "source_id": "my_satellite_export", "source_kind": "satellite_optical",
 "path": "data/ndvi.csv", "field_col": "field_id", "time_col": "date",
 "variables": {"ndvi": "ndvi"}, "quality_col": "clear_fraction", "min_quality": 0.8}
```

A variable named `ndvi` or `evi` feeds the vegetation verifier, `rain_mm` feeds the weather verifier, and anything else can feed a rule.

---

## Run it on Google Earth Engine

PhyState can pull **Sentinel-2 NDVI** (cloud-masked with the Scene Classification Layer, the same classes the VegFormer pipeline masks) and **CHIRPS rainfall** straight from Earth Engine for a field polygon, through two optional adapters, `gee_sentinel2` and `gee_chirps`.

> **Honest status:** the adapters are written and their parsing logic is unit-tested, but they have **not yet been run against live Earth Engine**. Expect small fixes on a first real run, and please open an issue with what you hit.

You need a Google account and a Google Cloud project registered for Earth Engine.

```bash
pip install -e ".[gee]"
earthengine authenticate
```

Then either use the Colab notebook [`notebooks/phystate_on_google_earth_engine.ipynb`](notebooks/phystate_on_google_earth_engine.ipynb) (in Colab: File → Open notebook → GitHub tab → paste this repo's URL), or the CLI with a claim that carries a field polygon:

```bash
phystate verify --claim examples/claim_gee_template.json --sources examples/gee_sources.json
```

Replace `YOUR-EARTH-ENGINE-PROJECT` in `examples/gee_sources.json`, and replace the placeholder polygon in `examples/claim_gee_template.json` with your field boundary (GeoJSON, longitude/latitude). Both are templates, not real claims.

Limits to know about: CHIRPS rainfall is about 5 km resolution, so it describes the area, not one field. Sentinel-2 medians are taken over the polygon at 10 m, and very small fields may return few clear pixels.

---

## Verdict logic

```mermaid
flowchart TD
    A[Judgements from all verifiers] --> Q1{Any main evidence?}
    Q1 -- No --> U1[Underdetermined]
    Q1 -- Yes --> Q2{Does any main evidence contradict the claim?}
    Q2 -- Yes --> C1[Conflicted]
    Q2 -- No --> Q3{Does any main evidence support the claim?}
    Q3 -- Yes --> S1[Supported]
    Q3 -- No --> Q4{Main evidence in the grey zone AND a supporting warning sign?}
    Q4 -- Yes --> C2[Conflicted]
    Q4 -- No --> U2[Underdetermined]
    style S1 fill:#2E7D32,color:#fff
    style C1 fill:#C62828,color:#fff
    style C2 fill:#C62828,color:#fff
    style U1 fill:#F2A900,color:#fff
    style U2 fill:#F2A900,color:#fff
```

- Supporting evidence (weather, most rules) can never produce *Supported*. It can only turn a grey-zone case into *Conflicted*.
- If two main sources disagree, the verdict is *Conflicted* and the disagreement is stated in the reasons.
- Missing records are *inconclusive*, never a contradiction: absence of a record is not evidence of absence.

The code is in `phystate/fusion.py`, about forty lines, tested case by case in `tests/test_verification.py`.

---

## Validation

> **Synthetic logic check, not field evidence.** `validation/run_synthetic.py` passes simulated fields through the real `phystate.verify()` code path. The data are generated from assumptions the detector shares, so clean separation in easy conditions is expected. It shows the decision logic is coherent and where it degrades. **It says nothing about accuracy on real fields.**

| Test | Status |
|---|---|
| Unit and integration tests (`tests/`) | 36 passing |
| Synthetic logic check (below) | run, reproduced on a second machine |
| **Real crop-field benchmark against known outcomes** | **not yet run** |

**Setup.** 5-day satellite revisit, 60% of passes lost to cloud, NDVI noise sd 0.05, 1,000 simulated fields per scenario, seed 20261204. Thresholds were calibrated on a separate healthy-only set, not on the test fields. The acceptable false-proceed rate (5%) was fixed before the run.

| Scenario (NDVI + weather) | Supported | Conflicted | Underdetermined |
|---|---|---|---|
| healthy | 85.3% | 0.1% | 14.6% |
| never planted | 0.0% | 90.1% | 9.9% |
| failed mid-season | 9.6% | 56.6% | 33.8% |
| misreported planting date | 9.6% | 31.7% | 58.7% |
| plot smaller than claimed | 0.0% | 46.4% | 53.6% |

| Evidence used | Failures wrongly accepted (pooled) | Healthy wrongly stopped | Failures left Underdetermined |
|---|---|---|---|
| NDVI only | 4.8% | 0.0% | 45.3% |
| NDVI + weather | 4.8% | 0.1% | 39.0% |

**Stress test.** Same thresholds, worse evidence:

<p align="center"><img src="docs/figures/fig4_stress.png" alt="Stress test heatmaps" width="95%"></p>

**Reading the results honestly**

- Failures wrongly accepted: 4.8% against the 5% limit, so it is met only narrowly. It comes from two hard cases: failures late in the season and small misreported-date shifts.
- Weather adds a modest gain (fewer failures left undetermined) and does not change the false-proceed rate. The gain depends on a generator assumption (60% of failures are drought-driven), so treat it as a design check.
- When evidence gets worse, PhyState does not become reckless: it sends more cases to a person. The cost is usefulness. At 80% cloud loss, or measurement noise of 0.12 or more, it accepts well under half of healthy fields.
- One cell of the stress grid exceeds the 5% limit (5.4%, at low noise and 60% cloud loss) and one sits at it (5.0%). With 300 fields per scenario per cell, each cell has roughly a 1-point sampling error.

**Reproduce:** `PYTHONPATH=. python validation/run_synthetic.py` (numpy only, about 30 seconds). It prints a results hash that matched across two machines with different numpy versions. Full tables: `validation/results/synthetic_results.md`.

**Limits of this check:** simulated data only; one corn-like crop curve; independent per-observation cloud loss; hand-chosen scenario parameters; no spatial effects; generator and detector share assumptions.

---

## Rules and adding a source

**Rules** put IoT, drone and enterprise data into the verdict without new code:

```json
{"id": "seed_purchase_before_planting", "variable": "seed_purchased_kg", "source_kind": "enterprise",
 "window_days": [-45, 10], "stat": "sum", "op": ">=", "value": 1,
 "on_fail": "contradicts", "role": "secondary"}
```

`window_days` is relative to the claimed planting date. `stat`: mean, min, max, sum, count, last. The rules in `examples/` are illustrative; this project does not validate rules.

**Adding a source** means registering one class:

```python
from phystate.adapters import EvidenceAdapter, register_adapter
from phystate.schema import Evidence, SourceKind

@register_adapter("my_api")
class MyApi(EvidenceAdapter):
    def load(self, claim):
        ...  # fetch for claim.field_id or claim.geometry; return daily series
        return [Evidence("my_api", SourceKind.OTHER, "ndvi", dates, values, units="index")]
```

---

## Limitations

- Validated on synthetic data only; the real-field benchmark is the first milestone.
- One claim type (*crop planted on date X*) and one generic row-crop curve. Crop- and region-specific curves are not built.
- Default thresholds are from a synthetic calibration and need recalibrating on labelled fields.
- Satellite evidence is only as good as the sky: cloud cover, haze and small fields reduce what can be said.
- Weather evidence cannot confirm a claim, and CHIRPS is coarse.
- Claim geometry is carried but not used by the file-based adapters.
- Rules are user-written and unvalidated.
- Not hardened for production: no authentication, service wrapper or data-protection controls.

## Roadmap

1. **Real crop-field benchmark** with known outcomes; recalibrate thresholds on it.
2. Run and harden the Google Earth Engine adapters; add a raster adapter (zonal statistics over the claim polygon).
3. Crop- and region-specific curve profiles.
4. More claim types (plot size, crop stage, asset condition) and a SAR verifier.
5. A service wrapper (API) once the verdict logic is validated on real data.

## Project structure

```
phystate-pipeline/
├── phystate/
│   ├── schema.py          Claim, Evidence, Assessment, AssuranceResult
│   ├── adapters/          tabular (CSV/TSV/JSON/JSONL), gee (Earth Engine), registry
│   ├── verifiers/         vegetation curve, weather dry spell, user rules
│   ├── fusion.py          the verdict rules
│   ├── pipeline.py        verify(), verify_from_specs()
│   ├── config.py          defaults (thresholds are explicit)
│   └── cli.py             phystate verify ...
├── examples/              synthetic claims, data in five formats, rules, GEE templates
├── validation/            synthetic generator, harness, results
├── notebooks/             Google Earth Engine / Colab notebook
├── scripts/make_figures.py  regenerates every figure from the code and results
├── docs/figures/          README figures
└── tests/                 36 tests
```

Regenerate the figures with `pip install -e ".[viz]"` then `python scripts/make_figures.py`.

## Get involved

PhyState is early. If you work in agricultural lending, crop insurance or remote sensing and would test it on real decisions, or you spot a flaw in the logic, please open an issue.

## Related

[`vegformer-maasai-mara`](https://github.com/Bmaina/vegformer-maasai-mara) is a separate project: a Sentinel-1/2 time-series encoder for the Maasai Mara ecosystem. The two are not integrated.

## License

MIT. See [`LICENSE`](LICENSE).
