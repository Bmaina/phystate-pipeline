"""Generate the SYNTHETIC example files in examples/data (fixed seed). Not real data.

F-001: crop planted 2025-05-05 as claimed.   F-002: claimed planted on the same date, but never planted.
"""
import csv
import json
import os
from datetime import date, timedelta

import numpy as np

from phystate.config import DEFAULT_CONFIG
from phystate.verifiers.vegetation import expected_curve

rng = np.random.default_rng(7)
V = DEFAULT_CONFIG["vegetation"]
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
os.makedirs(DATA, exist_ok=True)
PLANT = date(2025, 5, 5)
FIELDS = {"F-001": True, "F-002": False}  # field -> actually planted?


def truth(field, d):
    days = (d - PLANT).days
    if FIELDS[field]:
        return float(expected_curve(days, V)) * 1.0 + 0.0
    return 0.2 + 0.03 * np.exp(-0.5 * ((days - 90) / 25) ** 2)


season = [date(2025, 4, 1) + timedelta(days=i) for i in range(0, 214)]

# 1. satellite optical NDVI export (wide CSV, cloud-lost dates simply absent, quality column)
with open(os.path.join(DATA, "satellite_ndvi.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["date", "field_id", "ndvi", "clear_fraction"])
    for f in FIELDS:
        for d in season[::5]:
            if rng.random() < 0.45:  # ~55% of passes lost to cloud
                continue
            w.writerow([d.isoformat(), f, round(truth(f, d) + rng.normal(0, 0.04), 4),
                        round(rng.uniform(0.7, 1.0), 2)])

# 2. weather records (JSON, daily rainfall)
records = []
for f in FIELDS:
    for d in season:
        wet = rng.random() < 0.3
        records.append({"day": d.isoformat(), "parcel": f,
                        "precip_mm": round(float(rng.exponential(8.0)) if wet else 0.0, 1)})
json.dump({"records": records}, open(os.path.join(DATA, "weather.json"), "w"))

# 3. IoT soil sensors (JSONL, 4 readings per day: aggregated to a daily mean by the adapter).
#    Simple bucket model: moisture decays slowly and jumps with that day's rainfall.
rain_by = {(r["parcel"], r["day"]): r["precip_mm"] for r in records}
with open(os.path.join(DATA, "soil_sensors.jsonl"), "w") as fh:
    for f in FIELDS:
        m = 0.20
        for d in season:
            for h in (0, 6, 12, 18):
                bump = 0.004 * rain_by[(f, d.isoformat())] if h == 0 else 0.0
                m = float(np.clip(m * 0.985 + bump + rng.normal(0, 0.004), 0.05, 0.45))
                fh.write(json.dumps({"ts": f"{d.isoformat()}T{h:02d}:00:00Z", "device_field": f,
                                     "soil_moisture_vwc": round(m, 4)}) + "\n")

# 4. drone flight summaries (TSV; different column names and a different layout)
with open(os.path.join(DATA, "drone_flights.tsv"), "w", newline="") as fh:
    w = csv.writer(fh, delimiter="\t")
    w.writerow(["flight_date", "plot", "ndvi_mean"])
    for f in FIELDS:
        for d in [date(2025, 5, 25), date(2025, 6, 15), date(2025, 7, 5),
                  date(2025, 7, 25), date(2025, 8, 15), date(2025, 9, 5)]:
            w.writerow([d.strftime("%d/%m/%Y"), f, round(truth(f, d) + rng.normal(0, 0.02), 4)])

# 5. enterprise records (JSON list): input purchases exist only for the field that was planted
purchases = [{"record_date": "2025-04-28", "parcel": "F-001", "seed_purchased_kg": 180.0}]
json.dump(purchases, open(os.path.join(DATA, "enterprise_purchases.json"), "w"), indent=1)

for f in FIELDS:
    json.dump({"claim_id": f"CLAIM-{f}", "field_id": f, "planting_date": "2025-05-05",
               "crop": "maize", "as_of": "2025-10-01"},
              open(os.path.join(HERE, f"claim_{f}.json"), "w"), indent=2)
print("example data written to", DATA)
