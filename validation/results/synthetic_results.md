### Synthetic logic check (not field evidence)

Baseline: 5-day revisit, 60.0% cloud loss, NDVI noise sd 0.05, 1000 simulated fields per scenario, seed 20261204. Thresholds from a separate healthy-only calibration set: divergence < 0.1261 Supported, > 0.2522 Conflicted; dry spell > 17 days counts as weather stress.

**Verdicts by scenario, combined evidence (NDVI + weather)**

| Scenario | Supported | Conflicted | Underdetermined |
|---|---|---|---|
| healthy | 85.3% | 0.1% | 14.6% |
| never_planted | 0.0% | 90.1% | 9.9% |
| failed_midseason | 9.6% | 56.6% | 33.8% |
| misreported_planting_date | 9.6% | 31.7% | 58.7% |
| undersized_plot | 0.0% | 46.4% | 53.6% |

**Evidence modes compared (same simulated fields)**

| Mode | False-proceed (failures judged Supported, pooled) | False-stop (healthy judged Conflicted) | Healthy judged Supported | Failures left Underdetermined |
|---|---|---|---|---|
| satellite | 4.8% | 0.0% | 85.3% | 45.3% |
| combined | 4.8% | 0.1% | 85.3% | 39.0% |

Pre-set limit: false-proceed <= 5.0% (combined: 4.8%; met).

**False-proceed by failure scenario (combined)**

| Scenario | False-proceed |
|---|---|
| never_planted | 0.0% |
| failed_midseason | 9.6% |
| misreported_planting_date | 9.6% |
| undersized_plot | 0.0% |

**AUC of the continuous score, failure vs healthy (secondary metric)**

| Scenario | Satellite divergence | Weather dry-spell |
|---|---|---|
| never_planted | 1.000 | 0.504 |
| failed_midseason | 0.976 | 0.656 |
| misreported_planting_date | 0.985 | 0.495 |
| undersized_plot | 1.000 | 0.492 |

**Stress sweep (thresholds held fixed), combined: false-proceed rate**

| NDVI noise sd \ cloud loss | 40.0% | 60.0% | 80.0% | 90.0% |
|---|---|---|---|---|
| 0.03 | 5.0% | 5.4% (!) | 2.2% | 0.7% |
| 0.05 | 3.2% | 4.2% | 2.3% | 0.2% |
| 0.08 | 2.6% | 2.8% | 2.2% | 0.6% |
| 0.12 | 0.6% | 1.0% | 1.0% | 0.2% |
| 0.16 | 0.0% | 0.2% | 0.5% | 0.0% |

**Stress sweep, combined: healthy fields still judged Supported**

| NDVI noise sd \ cloud loss | 40.0% | 60.0% | 80.0% | 90.0% |
|---|---|---|---|---|
| 0.03 | 99.0% | 90.7% | 42.3% | 6.3% |
| 0.05 | 96.3% | 84.7% | 34.7% | 8.0% |
| 0.08 | 89.3% | 84.3% | 34.3% | 7.0% |
| 0.12 | 37.7% | 36.3% | 18.7% | 4.7% |
| 0.16 | 3.7% | 8.7% | 6.0% | 1.0% |

(!) = exceeds the pre-set false-proceed limit.
