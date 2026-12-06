"""Tabular adapter: CSV, TSV, JSON (list or {"records": [...]}) and JSONL.

One adapter covers satellite index exports, weather records, IoT sensor logs, drone
flight summaries and enterprise records, because they only differ in column names,
source kind and aggregation. Anything that is not tabular (rasters, APIs) needs its own
adapter; see README "Adding a source".

Spec keys
---------
adapter        "tabular"
path           file path (relative paths resolve from the sources file)
source_id      label used in the result
source_kind    satellite_optical | satellite_sar | weather | iot_sensor | drone | enterprise | other
format         csv | tsv | json | jsonl  (default: from file extension)
time_col       default "date"
time_format    optional strptime format; default ISO (time-of-day is ignored)
field_col      optional; rows are kept only where this column equals the claim's field_id
layout         "wide" (default): variables maps variable name -> column
               "long": variable_col + value_col; optional variables maps column labels -> names
variables      see layout
aggregate      {variable: mean|sum|min|max|last}; default mean
units          {variable: units}
quality_col    optional numeric column; rows below min_quality are dropped
min_quality    default 0
"""

from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from datetime import datetime

import numpy as np

from ..schema import Claim, Evidence, SourceKind, parse_date
from .base import AdapterError, EvidenceAdapter
from .registry import register_adapter

_AGG = {
    "mean": np.mean,
    "sum": np.sum,
    "min": np.min,
    "max": np.max,
    "last": lambda a: a[-1],
}


def _read_rows(path: str, fmt: str) -> list:
    if not os.path.exists(path):
        raise AdapterError(f"file not found: {path}")
    try:
        if fmt in ("csv", "tsv"):
            with open(path, newline="") as fh:
                return list(csv.DictReader(fh, delimiter="\t" if fmt == "tsv" else ","))
        if fmt == "jsonl":
            with open(path) as fh:
                return [json.loads(line) for line in fh if line.strip()]
        if fmt == "json":
            with open(path) as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                for key in ("records", "data", "rows"):
                    if isinstance(data.get(key), list):
                        return data[key]
                raise AdapterError(f"{path}: JSON object needs a 'records' (or 'data'/'rows') list")
            return data
    except (json.JSONDecodeError, csv.Error) as exc:
        raise AdapterError(f"{path}: could not parse as {fmt}: {exc}") from exc
    raise AdapterError(f"unsupported format {fmt!r}; use csv, tsv, json or jsonl")


@register_adapter("tabular")
class TabularAdapter(EvidenceAdapter):
    def _format(self, path: str) -> str:
        fmt = self.config.get("format")
        if fmt:
            return fmt.lower()
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        return {"ndjson": "jsonl"}.get(ext, ext)

    def _parse_time(self, raw):
        fmt = self.config.get("time_format")
        if fmt:
            return datetime.strptime(str(raw).strip(), fmt).date()
        return parse_date(str(raw))

    def load(self, claim: Claim) -> list:
        cfg = self.config
        for key in ("path", "source_id", "source_kind"):
            if key not in cfg:
                raise AdapterError(f"tabular adapter needs '{key}'")
        try:
            kind = SourceKind(cfg["source_kind"])
        except ValueError:
            raise AdapterError(
                f"source_kind {cfg['source_kind']!r} not valid; use one of {[k.value for k in SourceKind]}"
            )
        path = cfg["path"] if os.path.isabs(cfg["path"]) else os.path.join(self.base_dir, cfg["path"])
        rows = _read_rows(path, self._format(path))

        time_col = cfg.get("time_col", "date")
        field_col = cfg.get("field_col")
        quality_col = cfg.get("quality_col")
        min_quality = float(cfg.get("min_quality", 0))
        layout = cfg.get("layout", "wide")
        variables = cfg.get("variables", {})
        if layout == "wide" and not variables:
            raise AdapterError("wide layout needs 'variables': {variable_name: column_name}")
        if layout == "long" and not (cfg.get("variable_col") and cfg.get("value_col")):
            raise AdapterError("long layout needs 'variable_col' and 'value_col'")
        if layout not in ("wide", "long"):
            raise AdapterError("layout must be 'wide' or 'long'")

        if rows:
            needed = [time_col] + ([field_col] if field_col else [])
            if layout == "wide":
                needed += list(variables.values())
            else:
                needed += [cfg["variable_col"], cfg["value_col"]]
            missing = [c for c in needed if c not in rows[0]]
            if missing:
                raise AdapterError(
                    f"{path}: missing column(s) {missing}; found {sorted(rows[0].keys())}"
                )

        # collect[variable][date] -> list of values
        collect = defaultdict(lambda: defaultdict(list))
        n_rows = n_other_field = n_bad = n_low_quality = 0
        for row in rows:
            if field_col and str(row[field_col]).strip() != claim.field_id:
                n_other_field += 1
                continue
            try:
                day = self._parse_time(row[time_col])
            except (ValueError, TypeError):
                n_bad += 1
                continue
            if quality_col:
                try:
                    if float(row[quality_col]) < min_quality:
                        n_low_quality += 1
                        continue
                except (ValueError, TypeError, KeyError):
                    n_bad += 1
                    continue
            n_rows += 1
            pairs = []
            if layout == "wide":
                pairs = [(name, row[col]) for name, col in variables.items()]
            else:
                label = row[cfg["variable_col"]]
                pairs = [(variables.get(label, label), row[cfg["value_col"]])]
            for name, raw in pairs:
                try:
                    val = float(raw)
                except (ValueError, TypeError):
                    n_bad += 1
                    continue
                if np.isfinite(val):
                    collect[name][day].append(val)

        if n_rows == 0:
            self.warnings.append(
                f"{cfg['source_id']}: no usable rows for field {claim.field_id} "
                f"({n_other_field} rows belonged to other fields)"
            )
        if n_bad:
            self.warnings.append(f"{cfg['source_id']}: skipped {n_bad} unparseable value(s)")
        if n_low_quality:
            self.warnings.append(f"{cfg['source_id']}: dropped {n_low_quality} row(s) below min_quality")

        agg = cfg.get("aggregate", {})
        units = cfg.get("units", {})
        out = []
        for name, by_day in collect.items():
            func = _AGG.get(agg.get(name, "mean"))
            if func is None:
                raise AdapterError(f"aggregate for {name!r} must be one of {sorted(_AGG)}")
            days = sorted(by_day)
            vals = [float(func(np.array(by_day[d]))) for d in days]
            out.append(Evidence(
                source_id=cfg["source_id"], kind=kind, variable=name,
                times=np.array(days, dtype="datetime64[D]"), values=np.array(vals),
                units=units.get(name), meta={"adapter": "tabular", "path": os.path.basename(path)},
            ))
        return out
